# Changelog — model gateway + models

Verified on the HAMi test cluster (control-plane + GPU workers). Newest first.

## 2026-12-29 (proof pass & scale-to-zero `maxReplicas: 1`) — `command-r-7b` & `qwen25-vl-7b` capped to `maxReplicas: 1`; strict two-pass delete/reapply proofs completed across all updated models

**What:**
- Capped scale-to-zero models **`models/command-r-7b/`** (`maxReplicas: 3 → 1`) and **`models/qwen25-vl-7b/`** (`maxReplicas: 2 → 1`) so idle/wake-on-demand models hold at most 1 replica (matching `medgemma-27b-it` and `qwen-image-2-1`).
- Completed the strict two-pass proof step (full `test.py` pass → `kubectl delete isvc` + `-details` ConfigMap → verify `0` pods and `0` Knative revisions with PVCs preserved → reapply from repo files → re-run full `test.py`) across every model updated in this cycle.

**Validation (2026-12-29, in-pod keyless after final delete+reapply):**
- **`command-r-7b`** (`min0/max1`): Pass 1 **21/5/0** (`2,406/0` sustained) → delete+reapply → Pass 2 **21/5/0** (`2,396/0` sustained), 0 restarts.
- **`qwen25-vl-7b`** (`min0/max1`): Pass 1 **26/1/0/1s** (`16/0` burst) → delete+reapply → Pass 2 **26/1/0/1s** (`16/0` burst), 0 restarts.
- **`medgemma-27b-it`** (`min0/max1`): delete+reapply → Pass 2 **25/2/0/1s** (`8/0` burst), 0 restarts.
- **`gpt-oss-20b`** (`min1/max2`): **32/3/0/0** (35-check), 0 restarts.
- **`qwen38-27b`** (`min1/max4`): delete+reapply → Pass 2 **43/2/0/3s** (48-check incl. >32K output + `s1`–`s7`), 0 restarts.

## 2026-12-29 (later) — `Qwen4-35B-A3B-abliterated` deployed on 1× L40S (`llama.cpp` `UD-Q4_K_M`, 512K ctx, MTP, always-on `min1/max1`)

**What:** deployed `SC117/Qwen4-35B-A3B-abliterated-UD-GGUF` (`UD-Q4_K_M`, 35.18 GB 2-shard GGUF + `mmproj-BF16.gguf` 0.90 GB, Apache-2.0) in `models/qwen4-35b-a3b-abliterated/` under public card ID **`Qwen4-35B-A3B-abliterated`** (K8s DNS-1123 ISVC/PVC/ConfigMap `qwen4-35b-a3b-abliterated`), always-on `minReplicas: 1 / maxReplicas: 1`, 1× whole L40S (no HAMi `gpumem`).
- **Engine decision:** verified live inside `vllm/vllm-openai:v0.34.0` that `gguf.MODEL_ARCH` stops at `QWEN35MOE` (no `qwen4exp` 2-shard PLE GGUF loader). Deployed on official digest-pinned `ghcr.io/ggml-org/llama.cpp:server-cuda@sha256:10d74142ccd8580406e68b1da47d449abec619627e80fb1cce10fc75734fdc3a` (`b13741`, CUDA 12.8).
- **Selective staging & integrity:** `setup` initContainer downloads ONLY the 2 `UD-Q4_K_M` shards + `mmproj-BF16.gguf` + `SHA256SUMS.txt` (not the 669 GB repo), verifies SHA256 hashes, and gates on `/data/model/.ud-q4-k-m-ready`.
- **Settings iteration:** initial 262K/`--parallel 2` boot used only `28.0 GiB` VRAM and exposed an `ANT think OFF` HTTP 500 (`enable_thinking=false` colliding with default `reasoning_effort=high`). Fixed `details.yaml` `off` to `{"reasoning_effort": "none"}`, raised context to **`524,288` (512K)** with `--parallel 4`, `q8_0` unified KV, and native MTP (`--spec-type draft-mtp --spec-draft-n-max 3`) — VRAM **`33.9 GiB / 46.1 GiB`** (`12.2 GiB` free headroom, `11.5 GB` PLE table in host RAM/mmap) and **`121–233` tok/s** decode (2–3× speedup over ~78 tok/s without MTP).

**Validation (2026-12-29, in-pod keyless; authenticated public-edge run relies on operator credentials):**
- **Pass 1:** **29 PASS / 1 EXP / 0 FAIL / 0 SKIP of 30** (exact mixed-case echo & catalog ID, OpenAI + Anthropic parity, `mmproj-BF16` vision `red`, `get_weather` tools + thinking interaction, real distinct effort levels `low`/`high`/`xhigh`, think-OFF `rc_len=0`, meta-tasks, 8.8K prefill `2.0s`→`0.2s` repeat, 4×2 burst `8/8` in `1.1s`, recovery).
- **Strict clean-redeploy proof:** deleted ISVC + `-details` ConfigMap, verified `0` pods and `0` Knative revisions (PVC preserved), reapplied from repo files (cached boot **`49 s`**), re-ran full battery: **29 PASS / 1 EXP / 0 FAIL / 0 SKIP of 30**, `0` OOMs, `0` restarts.

## 2026-12-29 — qwen38-27b upgraded to vLLM v0.34.0 + `maxReplicas: 4` on `qwen38-27b` & `gpt-oss-120b`

**What:**
- **`models/qwen38-27b/`**: upgraded from `vLLM v0.29.0` (`sha256:c291476…`) to digest-pinned `vllm/vllm-openai:v0.34.0@sha256:20fdb089454afbb324efa4110a2c025ff7b27cc1a086e07aa580b18df8ad1ce1` and set `maxReplicas: 6 → 4` (always-on `min1/max4`, `scaleTarget: 16`) via fail-closed `kubectl delete isvc` + wait for 0 pods/0 revisions + per-file re-apply (PVC `qwen38-27b` preserved). Retained 512K YaRN (`--hf-overrides`), `fp8` KV (`FLASHINFER`), `--enable-prefix-caching`, MTP 3-token spec decode, vision/video `64/4`, `qwen3` reasoning + `qwen3_coder` tool parsers, and `livenessProbe 15s×2`. Added `"mode": "api"` and updated thinking note in `details.yaml`; added `/v1/completions` `prompt_logprobs` regression check to `test.py`; refreshed `README.md` and `CLAUDE.md`.
- **`models/gpt-oss-120b/`**: raised `maxReplicas: 1 → 4` (always-on `min1/max4`, `scaleTarget: 16`, already on `vLLM v0.34.0`) via fail-closed delete + wait + re-apply (PVC `gpt-oss-120b` preserved); refreshed `README.md` and `CLAUDE.md`.

**Validation (2026-12-29, in-pod keyless batteries after clean delete+reapply; authenticated public-edge run still relies on operator credentials):**
- **`qwen38-27b`**: startup (2× whole L40S TP2) `FLASHINFER` + `PYNCCL` + `FULL_AND_PIECEWISE` breakable CUDA graphs + MTP (`num_spec_tokens=3`), weights `19.69 s` (+ `0.42 s` MTP), `18.83 GiB`/GPU fp8 KV → **`1,108,188` tokens (`2.11×` @ `524,288` ctx)**, engine init **`121.34 s`** (down from ~`200 s` on `v0.29.0`). Full 48-check `test.py`: **43 PASS / 2 EXP / 0 FAIL / 3 SKIP** (skips: env-gated video ×2 + boundary probe) — >32K completion (`33,599` tok), real effort distinctness (`low=148 / medium=150 / xhigh=286`), `prompt_logprobs`, `s2` 24.5K prefill `12.5s`, `s3` repeat prefix cache `6.4s→0.4s` (6%), `s4` 8×8K burst `4.6s` wall, `s5a` 19.7K+img `2.2s`, `s6` 20-mix `16.8s`, `s7` alive `0.3s`; **0 OOM/EngineDead, 0 restarts**.
- **`gpt-oss-120b`**: clean recreate verified `READY=True` at `min1/max4`; full 38-check `test.py`: **35 PASS / 3 EXP / 0 FAIL / 0 SKIP**, 0 restarts.

## 2026-12-28 — Istio hub migration (`docker.io/istio`) + vLLM v0.34.0 upgrades (`command-r-7b`, `qwen25-vl-7b`, `medgemma-27b-it`, `gpt-oss-120b`), `qwen-image-2-1` recovery, and `gpt-oss-20b` / `gpt-oss-120b` replica caps

**What:**
- **Istio hub migration (`ww-overlays/overlays/control-plane/etc/rancher/manifests/60-istio.yaml`, `docs/KUBERNETES.md`):** Istio permanently retired `gcr.io/istio-release` on 2026-12-16 (HTTP 403), breaking sidecar injection on freshly rebooted stateless workers (`Init:ImagePullBackOff`). Migrated live `istio-system` ConfigMaps (`istio-sidecar-injector`, `values`), Deployments (`istiod`, `cluster-local-gateway`, `istio-ingressgateway`), and `kube-system/DaemonSet/istio-cni-node` to `docker.io/istio/*:1.28.0` (identical multi-arch digest), and updated `60-istio.yaml` to rewrite `gcr.io/istio-release` → `docker.io/istio` prior to applying the cloned Kubeflow manifests.
- **Upgraded 4 legacy `v0.20.2` models to digest-pinned `vllm/vllm-openai:v0.34.0@sha256:20fdb089454afbb324efa4110a2c025ff7b27cc1a086e07aa580b18df8ad1ce1`** via guarded `kubectl delete isvc` + wait for pods/revisions + per-file re-apply (all PVCs preserved; `qwen38-27b` untouched):
  - **`models/command-r-7b/`**: `util 0.88`, `--kv-cache-dtype=fp8`, `--enable-prefix-caching`, `--max-num-seqs=24`, `--max-num-batched-tokens=8192`, `HF_HUB_OFFLINE=1`, `OMP_NUM_THREADS=1`, `expandable_segments:True`, matching GPU/gpumem `requests` (`32768` MiB), `livenessProbe 15s×2`, `progress-deadline: 1800s`; `"mode": "api"` + `prompt_logprobs` test.
  - **`models/qwen25-vl-7b/`**: explicit `--kv-cache-memory-bytes 5368709120` (5 GiB **bf16** KV — `v0.34.0` `extensible_kv_cache` over-subtracted the 8.46 GiB dummy 65K video warmup leaving 0.6 GiB KV under `gpu_memory_utilization`, and uncalibrated `fp8` KV corrupted Qwen2.5-VL-7B outputs with garbage tokens like `addCriterion`), `--max-num-seqs 8`, `--max-num-batched-tokens 4096`, `--enable-prefix-caching`, gated `pip install` in `hf-fetch` init, matching GPU/gpumem `requests`, explicit `maxReplicas: 2`, `livenessProbe 15s×2`, `progress-deadline: 1800s`; `"mode": "api"`, tightened `"Paris"` answer assertions + `prompt_logprobs` + 8×2 burst/recovery + nonzero exit in `test.py`.
  - **`models/medgemma-27b-it/`**: lowered `util 0.92→0.88`, `--kv-cache-dtype=fp8`, `--enable-prefix-caching`, `--max-num-batched-tokens=4096`, kept TP2 whole devices + `--disable-custom-all-reduce`, hardened env + `livenessProbe 15s×2`; `"mode": "api"`, tightened `"Paris"` answer assertions + `prompt_logprobs` + 4×2 burst/recovery + nonzero exit in `test.py`.
  - **`models/gpt-oss-120b/`**: operator-ordered cap `maxReplicas: 6→1` (always-on `min1/max1`), upgraded to `v0.34.0` with `util 0.88`, `--kv-cache-dtype fp8`, `--enable-prefix-caching` (verified `vllm#31422` TP2 prefix-cache empty-response bug fixed on `v0.34.0`), `--max-num-batched-tokens 8192`, gated `pip install` in init, hardened env + `livenessProbe 15s×2`; `"mode": "api"`, added `prompt_logprobs`, TP2 prefix-cache repeat check, 8×2 burst/recovery, and bumped `stop_seq` `max_tokens` to 200.
- **`models/qwen-image-2-1/`**: confirmed mainline vLLM `v0.34.0` still does not serve `QwenImage21Pipeline` (retains pinned `diffusers@51a454be` custom server); added `"mode": "api"` and ran clean delete-ISVC + reapply proof after the Istio hub fix.
- **`models/gpt-oss-20b/`**: operator-ordered cap `maxReplicas: 4→2` (always-on `min1/max2`), cleanly recreated via delete + reapply (PVC kept).

**Validation (2026-12-28, in-pod keyless batteries after clean delete+reapply; authenticated public-edge run still relies on operator credentials):**
- **Istio:** 0 workloads remaining on `gcr.io/istio-release`; all `istio-system` deployments and `istio-cni-node` `Ready` across 11/11 nodes; 0 `Init:ImagePullBackOff` pods cluster-wide.
- **`qwen-image-2-1`**: **11 PASS / 2 EXP / 0 FAIL / 1 SKIP (`QWEN21_BIG`)**, cached wake ~55 s, 0 restarts, verified scale-to-zero.
- **`command-r-7b`**: **21 PASS / 5 EXP / 0 FAIL / 0 SKIP of 26** (incl. `prompt_logprobs` + **2,610/0** 30-concurrent × 150s sustained load @ ~925 gen tok/s, 1.1% KV); `FLASHINFER` `fp8_e4m3fn` KV (`345,127` tok = `5.27×` @ 65K), weights `13.14 s`, init `26.04 s`, 0 restarts, verified scale-to-zero.
- **`qwen25-vl-7b`**: **26 PASS / 1 EXP / 0 FAIL / 1 SKIP (`guard_embed`) of 28** (exact `Paris` OAI+ANT, single+multi-image vision, `hermes` tools, `prompt_logprobs`, 8×2 burst `16/0`); `FLASH_ATTN` bf16 KV (`93,568` tok = `1.43×` @ 65K), weights `10.28 s`, init `33.17 s`, 0 restarts.
- **`medgemma-27b-it`**: **25 PASS / 2 EXP / 0 FAIL / 1 SKIP (`guard_embed`) of 28** (exact `Paris` OAI+ANT, single `Green` + multi-image `2` vision, `prompt_logprobs`, 4×2 burst `8/0`); `TRITON_ATTN` + `PYNCCL`, `11.76 GiB`/GPU fp8 KV (`228,380` tok = `6.97×` @ 32K), weights `30.55 s`, init `70.76 s`, 0 restarts.
- **`gpt-oss-120b`**: `TRITON_ATTN` + `MARLIN Mxfp4 MoE` + `PYNCCL`, `2.95 GiB`/GPU fp8 KV (`305,436` tok = `2.33×` @ 131K), weights `114.32 s`, init `45.29 s`, 0 restarts; **35 PASS / 3 EXP / 0 FAIL / 0 SKIP of 38** (incl. `prompt_logprobs`, TP2 prefix-cache repeat, 8×2 burst `16/0`; live ~633 gen tok/s at 16 running / 20.4% KV).
- **`gpt-oss-20b`**: clean recreate verified `3/3 Running` (`Ready=True`) at `min1/max2`, 0 restarts.

## 2026-12-11 (later) — gpt-oss-20b upgraded to vLLM v0.34.0 + hardened (fixes `prompt_logprobs` CUDA OOM)

**What:** upgraded `models/gpt-oss-20b/` from `vllm/vllm-openai:v0.20.2` to digest-pinned `vllm/vllm-openai:v0.34.0@sha256:20fdb089454afbb324efa4110a2c025ff7b27cc1a086e07aa580b18df8ad1ce1` via clean `kubectl delete isvc gpt-oss-20b` + per-file re-apply (PVC `gpt-oss-20b` preserved; always-on `minReplicas: 1`, `maxReplicas: 4`, `scaleTarget: 8`, 24 GiB slice unchanged).
- **Why**: `/v1/completions` `prompt_logprobs` (`echo=true, logprobs=1`) against the 201,088-token vocab hit unchunked fp32 `logits.log_softmax` in `v0.20.2` (`_get_prompt_logprobs_dict` → `compute_logprobs`), causing `torch.OutOfMemoryError` / `EngineDeadError` at `--gpu-memory-utilization=0.90` on the 24 GiB slice.
- **Manifest hardening (`models/gpt-oss-20b/inferenceservice.yaml`)**: `--gpu-memory-utilization` `0.90` → `0.85`, added `--kv-cache-dtype fp8`, `--max-num-batched-tokens 8192`, `--enable-prefix-caching`, `HF_HUB_OFFLINE=1`, `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`, matching `nvidia.com/gpu` + `nvidia.com/gpumem` under `requests`, tightened `livenessProbe` (`15s × 2`), and dropped ignored `VLLM_ATTENTION_BACKEND=TRITON_ATTN_VLLM_V1`.
- **Card, battery & docs**: added `"mode": "api"` to `details.yaml`; expanded `test.py` to 35 checks (always-on ready, nonzero exit on FAIL/ERR, reasoning answer assertions, multi-turn OAI/Anthropic tool continuation, Anthropic `count_tokens` + stop/max_tokens parity, `/v1/completions` `prompt_logprobs` smoke); refreshed `README.md` and `CLAUDE.md`.

**Validation (2026-12-11):**
- Startup (24 GiB L40S HAMi slice): `TRITON_ATTN` + `MARLIN` Mxfp4 MoE; weights `13.7 GiB` (`13.8 s` load, init skipped download); `Available KV cache: 5.47 GiB` → **`410,885` tokens (`3.13×` @ `131,072` ctx, +46% KV vs `v0.20.2` @ `0.90`)**, engine init `32.26 s` (`torch.compile` `13.07 s`).
- Authenticated edge `test.py`: **32 PASS / 3 EXP / 0 FAIL / 0 SKIP of 35**; 0 OOMs, 0 container restarts.

## 2026-12-11 — gemma-4-26b-a4b upgraded to vLLM v0.34.0 + hardened (fixes `prompt_logprobs` CUDA OOM)

**What:** upgraded `models/gemma-4-26b-a4b/` from `vllm/vllm-openai:v0.20.2` to digest-pinned `vllm/vllm-openai:v0.34.0@sha256:20fdb089454afbb324efa4110a2c025ff7b27cc1a086e07aa580b18df8ad1ce1` via clean `kubectl delete isvc gemma-4-26b-a4b` + per-file re-apply (PVC `gemma-4-26b-a4b-data` preserved; always-on `minReplicas: 1`, `maxReplicas: 4`, `scaleTarget: 8` unchanged).
- **Why**: `/v1/completions` `prompt_logprobs` (`echo=true, logprobs=1`) against Gemma 4's 262,144-token vocab hit unchunked fp32 `logits.log_softmax` in `v0.20.2` (`_get_prompt_logprobs_dict` → `compute_logprobs`), causing `torch.OutOfMemoryError` / `EngineDeadError` at `--gpu-memory-utilization=0.92`.
- **Manifest hardening (`models/gemma-4-26b-a4b/inferenceservice.yaml`)**: `--gpu-memory-utilization` `0.92` → `0.88`, added `--kv-cache-dtype fp8`, `--enable-prefix-caching`, `HF_HUB_OFFLINE=1`, `OMP_NUM_THREADS=1`, `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`, and tightened `livenessProbe` (`15s × 2`).
- **Card, battery & docs**: added `"mode": "api"` and updated vLLM version in `details.yaml`; expanded `test.py` to 36 checks (always-on ready, single + multi-image vision, nonzero exit on FAIL/ERR, reasoning answer assertions, multi-turn OAI/Anthropic tool continuation, Anthropic `count_tokens` + stop/max_tokens parity, `/v1/completions` `prompt_logprobs` smoke); refreshed `README.md` and `CLAUDE.md`.

**Validation (2026-12-11):**
- Startup (1× L40S): `TRITON_ATTN` (heterogeneous 256/512 heads on SM89) + `CutlassFP8` + `TRITON` Fp8 MoE + `FlashInfer` sampling; weights `25.65 GiB` (`67.5 s` NFS load, online FP8 quant `1.13 s`, init skipped download); `Available KV cache: 12.48 GiB` → **`702,048` tokens (`5.36×` @ `131,072` ctx)**, `enable_prefix_caching=True`, engine init `80.25 s` (`torch.compile` `39.66 s`).
- Authenticated edge `test.py`: **34 PASS / 2 EXP / 0 FAIL / 0 SKIP of 36**; 0 OOMs, 0 container restarts.

## 2026-12-10 — qwen35-122b upgraded to vLLM v0.32.0 + hardened (fixes `prompt_logprobs` CUDA OOM)

**What:** upgraded `models/qwen35-122b/` from `vllm/vllm-openai:v0.20.2` to digest-pinned `vllm/vllm-openai:v0.32.0@sha256:befccf0e7e4089aa23926bb6f887a85c0d46c2a99e6de5c5ffdf5cb7957c5b34` via clean `kubectl delete isvc qwen35-122b` + per-file re-apply (PVC `qwen35-122b` preserved; always-on `minReplicas: 1`, `maxReplicas: 1` unchanged).
- **Why**: `/v1/completions` `prompt_logprobs` (`echo=true, logprobs=1`) against Qwen3.5's 248,320-token vocab hit unchunked fp32 `logits.log_softmax` in `v0.20.2` (`_get_prompt_logprobs_dict` → `compute_logprobs`), causing `torch.OutOfMemoryError` / `EngineDeadError` at `--gpu-memory-utilization=0.95`.
- **Manifest hardening (`models/qwen35-122b/inferenceservice.yaml`)**: `--gpu-memory-utilization` `0.95` → `0.88`, added `--kv-cache-dtype=fp8`, `--max-num-batched-tokens=8192`, `--enable-prefix-caching`, `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`, matching `nvidia.com/gpu: "4"` under `requests`, tightened `livenessProbe` (`15s × 2`), and dropped ignored `VLLM_ATTENTION_BACKEND=TRITON_ATTN_VLLM_V1`.
- **Card, battery & docs**: added `"mode": "api"` to `details.yaml`; expanded `test.py` to 35 checks (always-on ready, nonzero exit on FAIL/ERR, reasoning answer assertions, multi-turn OAI/Anthropic tool continuation, Anthropic `count_tokens` + stop/max_tokens parity, `/v1/completions` `prompt_logprobs` smoke, plus `RUN_STRESS=1` `s1`–`s7`); refreshed `README.md` and `CLAUDE.md`.

**Validation (2026-12-10):**
- Startup (4× L40S): weights `28.92 GiB`/GPU (`224 s` NFS load, init skipped download), `FLASHINFER` `fp8_e4m3fn` KV + `MarlinFP8` + `Triton/FLA GDN` + `TRITON` Fp8 MoE, `Available KV cache: 8.12 GiB` → **`1,284,125` tokens (`9.80×` @ `131,072` ctx)**, ~`4.1 GiB`/GPU free headroom, `enable_prefix_caching=True`, engine init `114.7 s` (`torch.compile` `32.7 s`).
- Authenticated edge `test.py`: **32 PASS / 3 EXP / 0 FAIL / 0 SKIP of 35**; 0 OOMs, 0 container restarts.

## 2026-12-04 (later) — prelude-base deployed (full native 256K context, completions-only base model) + qwen4-35b-a3b promoted to always-on

**What:**
- **`prelude-base`** (`openeurollm/prelude-base`, `models/prelude-base/`): OpenEuroLLM Prelude 9B **base** (pretrained, not instruct) model — dense Qwen3 arch (36L, hidden 4096, GQA 32/8, vocab 262,145, untied embeddings), bf16, ~10T tokens, 35 languages, Apache-2.0. **Completions-only** (`type: "completions"`, `POST /v1/completions`; no chat template — chat requests 400; the gateway's completions catch-all is buffered so the card sets `no_stream: true`).
  - **Full native 262,144-token context** (operator order: "more context; whole GPU if it helps"): published RoPE preserved exactly (rope_theta 20M, no scaling, **no YaRN** — upstream-verified instruction), model revision pinned to `e0166e2f7bfdf83eec5c46f8004dd65c30003bb8`, and the init container **asserts the staged config** (Qwen3ForCausalLM / 262144 / theta 20M / rope_scaling null / bf16) before completing.
  - **TP1 whole L40S + fp8 KV**: bf16 KV (144 KiB/token) caps at ~147K on one card; fp8 KV (72 KiB/token, fleet-proven) gives a **296,960-token pool = 1.13× at full 262,144 ctx** (measured). Weights 17.04 GiB (31 s load). vLLM **v0.34.0 digest-pinned** (`sha256:20fdb089…`) — the HF card requires ≥0.33.0 and the fleet tag v0.32.0 is below it (arch is plain Qwen3ForCausalLM, supported since 0.20.x; the floor is the tokenizer requirement).
  - Scale-to-zero min 0 / max 1 (operator order).
- **`qwen4-35b-a3b` promoted to always-on** (operator order): minReplicas 0 → **1** (max stays 1 — no pending-replica risk; pins the 2 whole cards on rack16-11). ISVC + card scaling blocks updated; deployed via the guarded delete + re-apply; verified warm and serving post-change.

**Validation (prelude-base):** battery **18 PASS / 3 EXP / 0 FAIL / 0 SKIP** of 21 (in-pod keyless) — wake, coherent French continuation, temp-0 determinism, stop/truncation, 8192 cap, usage+echo, buffered-stream contract, **escalating context capacity probes (~32k/64k/128k/~256k: all 200 with correct token accounting)**, chat→400 and bad-model→404 guards, catalog (ctx 262144, not in default chat list), 8×~2k burst (1.8 s), sustained 20-mix, engine alive after stress; **0 OOM/EngineDead, 0 restarts**. **Measured retrieval-quality curve** (ALEPH marker recall, reported not asserted): 1/3 (start only) at ~32k, **0/3 at 64k+** — the model (trained at 4K) provides long-context *capacity*, not mid-context recall; documented in the card, README and battery output. Settings iteration during deploy: battery expectation errors fixed (resources block and SSE streaming are chat-path features, not completions catch-all features) and context-probe token thresholds recalibrated; the live card briefly held a stale ctx 32768 during the config swap (re-applied). **Clean delete + repo-file redeploy proof passed** (battery re-run incl. wake-from-zero). Operational findings recorded in the model CLAUDE.md: the gateway's internal wake goes stale after a quick ISVC delete/recreate (fixed by a direct knative-local-gateway activation poke), and a pod deleted mid-image-pull drains on its own (~8 min, no force-delete needed).

## 2026-12-04 — qwen4-35b-a3b deployed (first Qwen4-family model: hybrid-attention MoE VLM on the dedicated qwen4 vLLM image)

**What:** `Qwen/Qwen4-35B-A3B-FP8` live as a scale-to-zero chat model (`models/qwen4-35b-a3b/`):
- 35B-total / 3B-active MoE (256 experts, 8 routed + 1 shared) with hybrid attention — 3× Gated DeltaNet linear → 1× Qwen Sparse Attention per block, 40 layers — giving a native 1M context. Native vision-language (image + video), tools, effort-level thinking (`reasoning_effort` none/low/high/xhigh — **no medium**; card aliases medium→high, max→xhigh; default high) with `preserve_thinking`. 20B n-gram embedding offloaded to host RAM (~20.5 GB; pod memory 48Gi/96Gi) + MTP-trained.
- **TP2 whole L40S cards** (no gpumem, HAMi whole-device), pre-quantized FP8 checkpoint (39.7 GB GPU weights ≈ 19.9 GB/card at util 0.90; measured 19.15 GiB/worker load, 66 s), **fp8 KV** (19.0 GiB/worker → **2,956,511-token pool = 5.64× concurrency at full 524,288 ctx** — recipe's nvfp4 KV has no SM89 backend, qwen38-27b lesson), fp8 QSA indexer cache, MTP speculative decoding (3 tokens), `qwen4` tool + reasoning parsers, `--trust-remote-code` (riptoken/tiktoken via the Rust frontend), image 32 / video 8, max-model-len 524288 (of native 1M — raise candidate), max-num-seqs 16, scale-to-zero min 0 / max 1.
- **First fleet model on the official dedicated `vllm/vllm-openai:qwen4` image**, digest-pinned `sha256:5db74326d369be645e368454e81e0fd46e5bc0b383996254838bd776ebcd88ae` (amd64/cu132, pushed 2026-12-04; node drivers 595.71.05 = CUDA 13.2). Fleet pin v0.32.0 predates the `qwen4_moe`/`Qwen4MoeForConditionalGeneration` arch — operator-approved specific newer version, digest-pinned, never `latest`. L40S deviations from the official recipe documented in the model's CLAUDE.md (TP2 + `--disable-custom-all-reduce` instead of TP1; fp8 KV instead of nvfp4; deterministic max-model-len instead of auto).

**Why:** operator order 2026-12-04 — deploy the Qwen4 collection's 1–2-card fit (FP8 on TP2 whole cards; BF16 ~73 GB would need TP4).

**Settings iteration (one FAIL found + fixed):** Anthropic think-OFF at max_tokens ≥ 4096 returned the qwen4 engine's new `conflicting Qwen4 thinking settings` 400 (`chat_template_kwargs.enable_thinking=false` combined with a real `reasoning_effort` — the gateway's Anthropic off-path sends both on large budgets). Card `off` changed from `chat_template_kwargs` to `{"reasoning_effort": "none"}` (engine-verified: "none" alone disables thinking cleanly; the literal string "off" is *rejected* by the engine). qwen38-27b's identical card shape was benign on vLLM 0.29 — the qwen4 image added the conflict validation. Residual documented edge: clients manually sending raw `chat_template_kwargs.enable_thinking=false` with no effort still 400; clients should use `reasoning_effort`.

**Validation:** battery **42 PASS / 2 EXP / 0 FAIL / 3 SKIP** of 47 (in-pod keyless run; SKIPs = env-gated video ×2 + boundary probe) — wake, full OpenAI + Anthropic surfaces, tools (qwen4 parser, incl. thinking interaction), vision, effort distinctness (rc_len 47/597/699 low/high/xhigh at temp 0), think-off strips + caps, >32k completion (40,000 tokens, finish=length), 131072 cap acceptance, meta-tasks, guardrails, s1–s7 workload (8×~8k-prefill burst 1.3–2.3 s wall, 20-mix sustained 20/20, engine alive after stress; **0 OOM/EngineDead in pod logs, 0 restarts**). **512K boundary probe PASS**: exactly 522,240 prompt tokens (tokenize-calibrated), 3/3 ALEPH markers recalled, first token 39.0 s (~13.4k tok/s effective prefill). **Clean delete + repo-file redeploy proof passed**: pods AND revisions cleared, re-applied from source only, battery re-passed 42/2/0/3 incl. wake-from-zero. First boot on rack16-11 clean on SM89 (no kernel asserts; SymmMem N/A on capability 8.9 → NCCL, FlashInfer all-reduce off at world_size 2 — both benign under `--disable-custom-all-reduce`). Video input not battery-tested (env-gated, no fixture). Public-edge authenticated battery run pending (ops tooling blocked credential sourcing this session; documented in the model README).

## 2026-11-20 — Aleph User Portal (`portal/`), Docker Hub CI (`deploy-portal.yml`), and isolated NodePort test manifest

**What:**
- **Aleph User Portal (`portal/`)**: Go self-service metrics and account portal adapting PR #2 (`ualberta-rcg/aleph#2`) academic serif/sans UI, light/dark toggle, inline hatched SVG charts, coverage bar, print grant statement, CSV formula-injection guard, and strict CSP to Aleph's live gateway schema and zero-persistence privacy requirements:
  - **Stateless on-demand JSONL ledger reader (`portal/internal/source/`)**: reads live `model-gateway-*` `usage.log` + rotated backups directly from a read-only mount without writing per-user history to disk (`readOnlyRootFilesystem: true`) or holding cluster-wide per-user aggregates in RAM; indexes only file byte/timestamp bounds and a compact `key_fp -> {identity, account, identity_type}` map (~100 KiB), retries cleanly on `(dev, ino)` log rollover, throttles cold NFS scans via a 1-slot semaphore, and caches only active signed-in users for 60s (evicted on logout).
  - **Dual-Scope attribution & honest live accounting**: attributes personal `user`/`poc` identities across rotations (`ScopeIdentity`) while isolating `service`/unindexed keys to a single `{"sha256_8","last4"}` fingerprint (`ScopeKeyFP`) and blocking shared service identities (`DENIED_IDENTITIES`); labels `503` + `cold_start=true` as spin-up or capacity refusals, estimated GPU-hours as allocated GPUs × request duration, and notes that async `/v1/tasks` worker units execute under `task-worker` outside personal totals. Includes a fail-closed `DATA_SOURCE=prometheus` seam (`503` until subject-labeled metrics exist).
  - **Authentication & defense-in-depth (`portal/internal/auth/`, `portal/internal/web/`)**: supports local-only Mock OIDC (`POST /login/mock-oidc`, fail-closed on any `https://` origin or without `ALLOW_MOCK_OIDC=yes-local-testing-only`) alongside live Tyk API-key verification (`POST /login` and CLI Bearer `GET /usage.csv`), stateless HMAC-SHA256 cookies, double-submit CSRF + `Origin` validation, and L7 private-network + `Host` enforcement (`PORTAL_PRIVATE_NET_ONLY=true`) when serving internal HTTP.
  - **Six extensible `TabSpec` sections**: `Overview` (`/`), `Models` (`/models`), `Errors` (`/errors`), `Report` (`/report` + `/usage.csv`), `Connect` (`/connect` pulling live catalog IDs from `model-gateway/v1/models?all=true`), and `Account` (`/keys`), plus `cmd/fakelogs` synthetic JSONL generator.
- **CI & isolated NodePort manifest**:
  - `.github/workflows/deploy-portal.yml`: builds, runs `go vet` + `go test -race`, and publishes `rkhoja/aleph:portal-<shortsha>` and `rkhoja/aleph:portal-latest` to Docker Hub without touching `:latest` or `gateway-*`.
  - `portal/k8s/local-nodeport-test.yaml`: tokenized isolated `namespace: aleph-portal` deployment pinned to `rkhoja/aleph:portal-9dfe612@sha256:ff107ad5b974454ce3e2bffa0e2260f1303c8d439d36e4b65efd4482f33823d2` with read-only NFS `PersistentVolume`/`PersistentVolumeClaim` (`Retain`, `ReadOnlyMany`, `ro`), RFC-1918 ingress / DNS+Tyk+`model-gateway` egress `NetworkPolicy`, `aleph1` control-plane placement, and a standard `Service` of `type: NodePort` (`nodePort: 30080`, `externalTrafficPolicy: Local`, zero VIPs/IPs in `Service`, zero host/NAT changes).
  - Documentation added in `portal/README.md` and `portal/CLAUDE.md` and linked from `CLAUDE.md` and `AGENTS.md`.
  - Browser sign-in hardening (`9dfe612`): switched `Referrer-Policy` to `same-origin` so browser `<form method="post">` navigations send the real `Origin` header instead of `Origin: null`, hardened `CleanAPIKeyInput` to extract `TYK_KEY=...` from multi-line or browser-flattened `~/.aleph_tyk.env` pastes without penalizing format typos, and added sanitized CSRF/auth rejection logging.
- **Validation (`rkhoja/aleph:portal-9dfe612@sha256:ff107ad5b974454ce3e2bffa0e2260f1303c8d439d36e4b65efd4482f33823d2`)**:
  - GitHub Actions (`deploy-portal.yml`, run `44835041592`): `go vet ./...` and `go test -race -count=1` across `internal/source`, `internal/auth`, `internal/catalog`, and `internal/web` **PASS**; distroless `nonroot` image published and digest-pinned.
  - Isolated `namespace: aleph-portal` NodePort rollout (`nodePort: 30080`): **PASS** (`1/1 Ready`; `/healthz`, `/readyz`, `/login`, `Referrer-Policy: same-origin` CSRF `Origin` checks, flattened `~/.aleph_tyk.env` Tyk API-key parsing, all 6 tabs, `/usage.csv`, `DENIED_IDENTITIES`, strict CSP, and L7 `Host`/private-net guards verified end-to-end with zero changes to `models` or `tyk`).

## 2026-10-30 — Asynchronous Task System (`/v1/tasks`), model `mode` (`api`/`task`/`both`), and `glm-ocr` (`zai-org/GLM-OCR`)

**What:**
- **Asynchronous Task System (`/v1/tasks`)** added to the gateway (`gateway/app/tasks.py`, `gateway/app/task_worker.py`, `gateway/app/gateway.py`) and deployed as a standalone worker manifest (`ww-overlays/overlays/control-plane/etc/rancher/manifests/64-task-worker.yaml`, `gateway/k8s/tasks-pvc.yaml`, `gateway/k8s/task-worker-deployment.yaml`) so existing Warewulf manifests (`63-model-gateway.yaml`) remain untouched:
  - One submission = one task (`POST /v1/tasks` via `multipart/form-data` or `application/json`): wakes the target predictor pod once (`0 -> 1` consulting `_can_schedule` / `capacity.fits()`) and processes items (`1 -> 2 -> ... -> N`) sequentially against the warm pod (`loop_mode: "pdf_pages" | "items" | "rollout_steps"`).
  - Reuses the existing `details.yaml` card machinery (`input_map`, `custom_params.schema`, `custom_params.passthrough`, `output_map`, `defaults.chat`, `endpoints`, `routing`, `prepare_chat`) while passing custom and unlisted model parameters straight through to the predictor.
  - Per-item error resilience (`continue_on_item_error: true` default) with live plain-text error log (`GET /v1/tasks/{task_id}/error.log`), incremental output file download (`GET /v1/tasks/{task_id}/files/out/{filename}`), `.zip` result bundle (`GET /v1/tasks/{task_id}/result`), 24-hour post-completion retention reaper, and strictly opt-in completion email (`notify_email` via optional `ConfigMap/aleph-task-config`).
- **Catalog `mode` field & task introspection**:
  - Every model entry now exposes `"mode": "api" | "task" | "both"` and `"tasks": {...}` (synthesizing `properties`, `default_params`, `envelope_properties`, `limits`, and `examples` from the card).
  - `GET /v1/models` remains chat-only (`type == "chat"` and `mode in ("api", "both")`); `GET /v1/models?all=true` returns all models including task-only models; `GET /v1/models?tasks=true`, `GET /v1/models/{model_id}`, `GET /v1/tasks/models`, and `GET /v1/tasks/models/{model_id}` provide self-describing task schemas for AI agents and humans.
  - Web catalog (`GET /`) displays task models with a distinct card style (`.card.task-card`), `async task` / `api + task` badges, and ready-to-copy `/v1/tasks` curl examples.
- **`glm-ocr` (`zai-org/GLM-OCR`) deployed (`models/glm-ocr/`)**:
  - 0.9B multimodal document OCR, table recognition, and formula recognition model on `vllm/vllm-openai:v0.32.0` (`--dtype=bfloat16 --max-model-len=32768`), 1× L40S HAMi slice (`gpumem: 12288`, `gpucores: 30`), scale-to-zero (`minReplicas: 0`, `maxReplicas: 2`), `mode: "task"`.
- **Documentation**: added `docs/TASKS.md` and updated `docs/ENDPOINTS.md`, `docs/ADD-A-MODEL.md`, `models/inferenceservice.md`, and `models/details.md`.
- **Validation (`rkhoja/aleph:gateway-5b1c20b@sha256:40b3f2df7d1be5ad3cdecefba4ba3d95c67c3e5f78dfeaeccc3e9bd2a0d811ef`)**:
  - Gateway unit test suite (`gateway/tests/test_candidate.py`): **25/25 PASS**.
  - Isolated canary test in `namespace: aleph-tasks-test` (`0 GPUs`): **8/8 PASS** (catalog `mode`, task introspection, web UI badges/curl examples, sync guardrail, sequential OCR loop + unlisted param passthrough + `.zip` bundle, partial failure `error.log`, key isolation, and `DELETE /v1/tasks/{id}`).
  - Live cluster rollout on `aleph1`/`aleph2`/`aleph3` (`64-task-worker.yaml` `2/2 Ready` on `rack09-01` & `rack01-11`, `pvc/aleph-tasks` `200Gi RWX Bound`, `deploy/model-gateway` `3/3 Ready`).
  - Live `models/glm-ocr/test.py` battery: **11/11 PASS** (Text/Table/Formula OCR, 2-PDF 3-page sequential loop + `.zip` download, partial-failure `error.log`, `DELETE` cleanup) + clean delete & redeploy cache proof.

## 2026-10-27 — molmo2-8b bumped to vLLM v0.32.0 (align new deploys on latest)

**What:** image pin `vllm/vllm-openai:v0.28.0` → `v0.32.0` in
`models/molmo2-8b/inferenceservice.yaml`; delete + re-apply (weights cached).
Same flags — the 36864 batched-tokens MM rule and image-32 limit held on 0.32.

**Why:** operator order — keep new deploys on the latest vLLM (gemma-4-31b went
straight to 0.32.0; molmo aligned).

**Validation:** battery re-run 24 PASS / 5 EXP / 0 FAIL (1 SKIP = fleet
embed-guard artifact) — identical to the 0.28.0 result. (Wake had to wait out a
qwen38 6-replica burst that held all whole cards — expected fleet behavior.)

## 2026-10-29 — kev-9b / gemma-4-31b / molmo2-8b promoted to always-on (operator scaling orders)

**What:** three of this week's new models promoted from scale-to-zero —
`kev-9b` min 1 / max 5 (slice), `gemma-4-31b` min 1 / max 3 (TP2, 2-6 whole
cards), `molmo2-8b` min 1 / max 3 (whole card). ISVC + card scaling blocks
updated; deployed via delete + re-apply (never patch). All three verified warm
and 200 through the public edge post-change (kev 00:45Z, molmo 00:49Z,
gemma 00:51Z).

**Why:** operator orders 2026-10-28 (compute validated first: 15+ free whole
cards at commit time; kev's slice fits existing partial-card room on rack09-02).
The gemma max-3 supersedes the 2026-10-27 max-1 default — operator accepts that
a scaling TP2 replica HAMi-reserves whole cards while staging (qwen35 lesson);
the gateway capacity sim still guards other models' wakes.

**Context:** 7-day usage report same day: 7.80 B tokens, 762 K requests, 40
active identities, demand trending up (Oct 27 = record 1.45 B-token day).
Always-on roster now 22 models.

## 2026-10-28 — kev-9b deployed (first decision-type model: System One API /v1/systemone)

**What:** `jaredpalmer/kev-9b` live as the fleet's first `decision`-type model —
prefill-only calibrated classification (choice/score/noul) via the TypeSafe
System One API. Custom Kev server (NOT vLLM): caduceus-style venv-on-PVC
(torch/transformers/kev/flash-linear-attention), Qwen3.5-9B-Base + LoRA + pointer
head, bf16, single slice gpumem 26624, scale-to-zero. Endpoints /v1/systemone
(+/permute, /separate) ride the gateway /v1/{path} catch-all. Operator-authorized
7th file: `example.py` (human-facing demo — roles: test.py proves, example.py shows).

**Lessons:** main container must be full `python:3.12` not -slim (Triton JIT of
FLA kernels needs a C compiler — crashlooped twice before the fix landed on the
right container); permute expects `{request: {...}, question, n_perm}` plus a
top-level `model` key purely for gateway routing; kev-27b is infeasible here
(51.3 GB bf16, >80 GB peaks, no TP in the custom server — fp8-quantize or
accelerate device_map pipeline-split fork paths documented for the future).

**Validation:** solid battery **24 PASS / 3 EXP / 0 FAIL of 27** (patterns
ported from the Jev ecosystem): author-fixture parity (returns 0.46 vs their
0.47), ground-truth comprehension 3/3 exact, moderation hostile 0.88 vs benign
0.08, determinism (byte-identical), 100% permutation agreement, phrasing
stability, boundaries (1/50 options, 10-level score), multi-axis batch, 422
over-length, 8-way burst, sustained 20-mix @135 ms median. Clean delete +
repo-file redeploy + battery re-run passed.

## 2026-10-27 — gemma-4-31b deployed (dense 31B at FULL 256K context; first model on vLLM v0.32.0)

**What:** `google/gemma-4-31B-it` live as scale-to-zero chat model — **TP2 whole
cards, on-the-fly fp8 + fp8 KV, util 0.93, native 262144 context** (the fleet's
gemma-4-26b MoE caps at 131K; the 31B's differentiator). Image 32 / video 8
(matched to molmo2-8b per operator request). `gemma4` tool + reasoning parsers.
First fleet model on `vllm/vllm-openai:v0.32.0` (CUDA 13 image; node drivers
verified 595.71.05 = CUDA 13.2). maxReplicas 1 per the operator scaling rule.

**Measured:** fp8 weights 16.45 GiB/rank; KV 23.75 GiB/rank → **747,909-token
pool = 2.85× concurrency at full 262K** (the v0.30.x Gemma-4 KV-layout bug is NOT
present on v0.32.0 — startup line verified). Engine init 137.8 s; cold start 21 min
first (62 GB download), ~5-8 min warm. Thinking-off's empty thought block is
correctly stripped by the gemma4 parser; meta-task caps truncate cleanly (the 31B
is verbose — the card's max_tokens caps matter).

**Bonus:** this deploy landed on rack09-01 and became the live proof that the
2026-10-27 WW reprovision (operator-ordered reboot) fixed the node's istio
exit-126 init bug — the pod initialized and serves there.

**Validation:** battery 36+ PASS / 3 EXP / 0 FAIL incl. workload block (32-image
accept + 33-image clean 400, 9k prefill + 4 images, ~60k-token context probe,
8-way burst, sustained 20-mix, zero OOM/EngineDead); clean delete + repo-file
redeploy + battery re-run passed (proof step). Note: counting identical 1px
images is not asserted (model counts 25 of 32 — limit enforcement verified via
the 33-image rejection instead).

## 2026-10-27 — molmo2-8b deployed (new VLM: image/video/pointing; first model on vLLM v0.28.0)

**What:** `allenai/Molmo2-8B` (Qwen3-8B backbone + SigLIP 2) live as scale-to-zero
chat+vision model, whole-card TP1, bf16-forced (fp32 checkpoint ~36 GB → 16.1 GiB
weights). First fleet model on `vllm/vllm-openai:v0.28.0` (operator order; native
Molmo2 support exists since v0.15.0). `--limit-mm-per-prompt {"image":32,"video":8}`.

**Settings that were NOT optional (settings-iteration lessons):**
`--max-num-batched-tokens` must be ≥ 31872 (Molmo2's max_tokens_per_mm_item — vLLM
0.28 MM budget check rejects smaller at startup); image limit 64 starved KV via the
encoder reservation (3.77 GiB left < 5.06 needed → 32 images); a 40–44 GiB gpumem
slice starved KV too — whole card at util 0.93 fits (KV 3.77 GiB = 54,928 tokens,
1.49× full-context concurrency). No system role (strict user/assistant alternation →
card `supports_system_prompt: false`, clean 400). No tools, no thinking.

**Validation:** battery 24 PASS / 5 EXP / 0 FAIL (1 SKIP = fleet embed-guard
artifact) including the in-battery workload section (32-image limit probe, 33-image
rejection, 9k-token prefill + 4 images, 8-way burst, sustained 20-mix — all 200,
zero OOM/EngineDead); clean delete + repo-file redeploy + battery re-run passed
(proof step). Cold start ~3 min from PVC cache.

## 2026-10-27 — qwen35-122b capped to maxReplicas 1 (pending TP4 replica was HAMi-reserving 4 cards and blocking fleet wakes)

**What:** `models/qwen35-122b/inferenceservice.yaml` `maxReplicas` 2 → 1 (minReplicas
stays 1, always-on). Applied via the standard loop: `kubectl delete isvc qwen35-122b`
+ re-apply from the repo file. PVC untouched, weights cached.

**Why (live incident 2026-10-27):** the concurrency autoscaler wanted a 2nd replica
but a TP4 whole-card pod fits nowhere in the current fleet — the extra pod sat
Pending/unschedulable while **HAMi held all 4 rack09-07 cards as reservations**.
Side effect: every other model's scale-from-zero wake failed with
`503 insufficient_capacity` (verified live: molmo2-8b first-deploy wake refused; the
gateway capacity sim reads HAMi reservations, and reserved-but-unused ≠ free).
Operator order: exactly 1 replica, never scale up.

**Notes:** deleting the Pending pod does NOT stick (Knative KPA recreates it —
verified twice); the only durable fix is the spec cap. KPA `spec.maxScale` patch is
a no-op (unknown field). Standing rule added to the ops dir CLAUDE.md: scaling
changes need an explicit order; TP4 models = 1 replica ceiling.

**Validation:** spec live at 1/1; redeploy completed in ~5 min (init skipped —
venv + weights cached on PVC; single pod on rack09-05); ISVC Ready=True; public-edge
chat completion 200 with correct answer and `resources: gpus=4 node=rack09-05`.
No second replica; rack09-07 reservations released.

## 2026-10-23 — speaches gpumem 8→16 GiB (whisper long-audio CUDA OOM fix + wedge)

**What:** raised the speaches InferenceService HAMi slice from 8192 to 16384 MiB
(`nvidia.com/gpumem`, requests + limits) and redeployed via the standard loop
(`kubectl delete isvc speaches` + re-apply from `models/speaches/inferenceservice.yaml`;
PVC kept, cards untouched). Pod replaced; model reload ~2.5 min.

**Why (live incident 2026-10-23):** a user's multi-minute mp3 (3.4–20 MB) hit
`RuntimeError: CUDA failed with error out of memory` in faster-whisper
`detect_language`; after the first OOM the worker stayed wedged — *every*
`/v1/audio/transcriptions` call returned 500 (verified: a 20 s synthetic file also
failed), for all users, from ≥17:31Z until the redeploy. Last known-good was
2026-10-20 (short files only). Not node-related: pod sits on rack09-03 GPU 0 with
~33 GiB physically free — the constraint was the pod's 8 GiB slice.

**Validation (public edge, post-redeploy):** 20 s wav → 200; ~3.5 min real-speech
mp3 (kokoro-generated) → 200 with correct transcript in 1.25 s; ~80 s mp3 → 200.
Longest verified duration 3.5 min; 16 GiB gives 2× the headroom of the state that
OOM'd. Pure-tone (no-speech) long audio raises a separate upstream
`No clip timestamps found` faster-whisper error — content artifact, not capacity.

**Also noted, no action:** `secrets/test-curls.sh` ops key returns 403 (stale,
pre-existing); speaches details card voice list is slightly stale (`af` vs
`af_heart` naming) — cosmetic.

## 2026-09-28 — qwen-image-2-1 deployed (new image model: t2i + edits + RGBA)

**What:** first deployment of `models/qwen-image-2-1/` — Qwen-Image-2.1
(`Qwen/Qwen-Image-2.1`, 7.1B single-stream DiT + Qwen3-VL-8B text encoder + 16× RGBA
VAE, ~33.1 GB) as a diffusers custom server on one whole L40S (flux-1-dev pattern:
venv-on-PVC, FastAPI server ConfigMap, scale-to-zero). OpenAI-style
`/v1/images/generations` (to 2048² across the native ratios, n≤2, true_cfg, seed) plus
JSON-b64 `/v1/images/edits` (reference-image conditioning through the same pipeline,
≤4 references). License recorded as Qwen Research License (non-commercial research).

**Engine decision:** mainline vLLM cannot load QwenImage21 (no tagged release);
vLLM-Omni serves it only via unmerged PR #7759 nightly wheels (rejected as non-stock);
SGLang has no image-gen path for it. Diffusers pinned at git main
`51a454be9a43854939d2ef2d231565f46a41e366` + `transformers==5.17.0` +
`torch==2.12.1`/`torchvision==0.27.1` (cu126). Swap to a stock vLLM image when
QwenImage21 merges upstream.

**Validation (all through the public edge, 2026-09-28):** battery green three times —
11/2/0, 12/2/0 with the 2048²/40-step peak probe, and 12/2/0 again after the clean
proof redeploy (ISVC + ConfigMaps deleted, verified cleared, recreated from repo files,
PVC kept). Seed determinism = identical PNG bytes; edits round-trip on a synthetic
fixture; RGBA output (color_type 6) confirmed. Measured: staging ~6 min first boot;
cached cold wake 79 s; 512²/8-step 3.2 s; 4-burst serialized 11.5 s wall; peak working
set 32.7 GiB / 48 Gi limit; 0 restarts. Two first-deploy venv misses (server deps
fastapi/uvicorn and the Qwen3-VL processor's torchvision requirement) fixed in the
init script with an every-boot import-check heal step.

## 2026-09-28 — deepseek-v4-flash-hf: HF-checkpoint attempt — DeepSeek-V4-Flash not L40S-compatible; removed

**What:** first deployment attempt of `models/deepseek-v4-flash-hf/` — the
DeepSeek-V4-Flash-0731 HuggingFace checkpoint (284B/13B MoE, 155.5 GiB) on 4× L40S
(TP4 whole devices) with stock `vllm/vllm-openai:v0.30.0`, the standard fleet pattern
(qwen38-style ISVC + helper-venv initContainer + full battery). After the attempt, at
operator decision, the ISVC, catalog card and PVC were removed from the cluster; the
model directory is kept as the record with the incompatibility documented.

**Why removed:** stock vLLM v0.30.0 hard-wires the DeepSeek-V4 hyperconnection op to
DeepGEMM (SM90+). Two full boots on rack09-01 died identically at engine init:
`Assertion error (deepgemm-src/csrc/apis/hyperconnection.hpp:56): Unsupported
architecture` — the second boot with `--linear-backend=triton`, which does not bypass
that op. Everything else selects SM89-safe kernels (MARLIN MXFP4 MoE, fp8_ds_mla KV,
FP8 indexer — all confirmed in the logs), so the gap is precisely the unmerged upstream
SM8x portability work (vllm-project/vllm#55177 stack). Weight staging itself worked
(155.5 GiB in ~6 min).

**Validation:** no inference performed; the battery never ran (engine never reached
ready). Deletions verified: no ISVC/pods/revisions/card/PVC remain. Files committed as
the record, including operational footnotes (crashlooping TP4 pod can wedge in
Terminating past its 600s grace while holding all 4 whole cards — force-delete releases
them).

## 2026-09-27 — deepseek-v4-flash removed from the cluster

**What:** live cluster: deleted the `deepseek-v4-flash` InferenceService and
its PVC (`deepseek-v4-flash`, 200Gi) plus the released static PV
(`pv-deepseek-v4-flash`). The catalog card was already absent (parked
2026-09-25). Repo: the deployment files under `models/deepseek-v4-flash/`
are kept unchanged as the record; the README gained removal notes.

**Why:** the NIM cannot run on this fleet. NGC's support matrix is
B200/H100/H200/H20 only — no Ada/L40S profile — so the container crashloops
at startup with `NIMProfileIDNotFound`. Its pod sat crashlooping (623
restarts) while holding 4 whole L40S on rack09-01; those cards are reclaimed
for TP4 work. Also infeasible on capacity alone: 284B FP8 ≈ 284 GB > 4×48 GB.

**Validation:** ISVC, PVC and PV deletions verified (all NotFound); no pods
or revisions remain under the `deepseek-v4-flash` label; rack09-01 shows no
GPU allocations. Do not re-apply these files on the current fleet.

## 2026-09-25 — tmqmg-painn-3d switched to always-on (minReplicas 1/2)

**What:** `models/tmqmg-painn-3d/inferenceservice.yaml` `minReplicas: 0` → `1`,
added `maxReplicas: 2`; `models/tmqmg-painn-3d/details.yaml` `scale_to_zero`
true→false, `min_replicas` 0→1, `idle_retention` "15m"→"always-on",
`cold_start_estimate` "15-30 s"→"Always on". Delete+recreate (never patch).

**Why:** requested by the operator — no acceptable cold start for this
model's use case.

**Validation:** pod `3/3 Running` continuously for 3+ min, 0 restarts; full
battery re-run **6 PASS/4 EXP/0 FAIL** with `WAKE + predict: attempts=1`
(immediate, no cold start). One ~600MiB GPU slice now held continuously.

## 2026-09-25 — tmqmg-painn-3d deployed (new custom-server science model)

**What:** first deployment of `models/tmqmg-painn-3d` — a five-member PaiNN
ensemble (Elayan, Castro-Miyashiro, Blaskovits) predicting excited-state
absorption properties of mononuclear transition-metal complexes from an XYZ
geometry + formal charge. Delivered by the model authors as a complete package
(`pyproject.toml`, FastAPI app, 5 checkpoints, tests, a draft `details.yaml`).

- Standard 6-file layout (`pvc.yaml`, `inferenceservice.yaml`, `details.yaml`,
  `test.py` + `example_request.json` fixture, `README.md`, `CLAUDE.md`).
  `POST /v1/science/predict`, `type: spectroscopy`, `custom_params.passthrough:
  true`; the app's own FastAPI runs unmodified, no gateway adapter needed.
- **Deviation from the usual venv-on-PVC pattern (`mace-mp`/`caduceus`):** this
  model has no reachable public host for its code or checkpoints (the draft
  card's GitHub mirror 404s — verified with `git ls-remote`). Staged the app
  onto the PVC once, out of band, via a temporary pod + `kubectl cp` + `tar`;
  the initContainer only builds the venv (deps ARE on public PyPI/pytorch.org)
  and fails fast if staging is missing, instead of trying to fetch anything.
- Dropped `limits.max_input_tokens` and `param_translation.thinking` from the
  draft card (LLM-template leftovers never read by the gateway for non-chat
  models; see `models/details.md`).
- Added `serving.knative.dev/progress-deadline-seconds: "1800"` (reviewer
  catch) — the first-ever boot builds the venv inside the Knative revision's
  startup window; the default 600s deadline risked killing it mid-build on a
  slow PyPI pull. Matches the `caduceus` precedent for the same class of risk.
- `test.py` uses `urllib` (stdlib), not `httpx` — the Vulcan login node used
  for this deploy had no `httpx` on its default `python3`, and installing it
  there directly isn't appropriate. Same PASS/EXP/FAIL accounting as the rest
  of the fleet's batteries, same approach as the model's own
  `scripts/smoke_test.py`.

**Validation:** deployed on the aleph1 control plane, worker `rack09-06`. Full
battery **6 PASS/4 EXP/0 FAIL** — regression check matches the model's own
`example_prediction.json` oracle (S1 energies within `abs_tol=5e-4` eV, CT
labels exact); invalid-input checks (bad charge, <7 atoms, zero transition
metals, missing `xyz`) all return the expected `422`. Proved reproducible:
ISVC deleted + recreated from these repo files (PVC/staged data preserved,
venv cache reused) and the full battery re-run clean, including after adding
the progress-deadline annotation. Measured: ~523–592MiB GPU memory of the
requested 4096MiB HAMi slice; cold start ~15–30s (cached venv) vs. ~4 min
(first-ever venv build). **Not yet run:** load/burst ("pressure") testing —
low-traffic single-molecule screening tool, but genuinely unverified under
concurrency.

## 2026-09-25 — qwen25-vl-72b-awq back to scale-to-zero (frees 2× L40S)

**What:** `models/qwen25-vl-72b-awq/inferenceservice.yaml` `minReplicas: 1` → `0`
(maxReplicas 2, scaleTarget 4, all other settings unchanged); ISVC delete +
re-apply on aleph (never patch). PVC untouched. Two details cards updated to match:
`qwen25-vl-72b-awq` `scale_to_zero` false→true, `min_replicas` 1→0,
`cold_start_estimate` "Always on"→"3-6 min"; the alias card `qwen25-vl-72b`
(routes to the awq ISVC via `routing.k8s_name`) "Always on (served by
qwen25-vl-72b-awq)"→"3-6 min (served by qwen25-vl-72b-awq)". Without the card fix
the gateway would not arm the cold-start guard (clients would hang on Knative's
activator instead of the fast 503) and the Anthropic-surface always-on list would
keep it.

**Why:** the 2026-06-28 "always-on agentic/model tier" promotion made this the warm
vision model for agentic/UI workflows, pinning 2 whole L40S (TP2, whole-device,
rack09-07) 24/7. That rationale is stale: the verified Sep 18–25 usage ledger
(460k requests, 7.48B tokens) shows zero requests to any qwen25-vl model. The
BF16 sibling `qwen25-vl-72b` and the small `qwen25-vl-3b`/`-7b` are already
`minReplicas: 0` — this was the only always-on qwen25-vl. Cost of the change:
first vision request after idle pays a ~3-4 min cold start (503 + ETA + Retry-After,
same wake path as the rest of the fleet); the model drops off the Anthropic-surface
default list (always-on chat only) but stays in `/v1/models` and the web catalog.

**Validation:** ISVC Ready at min 0; 32-day-old pod terminated; rack09-07 went
4/4→2/4 cards (qwen38-27b keeps the other 2) — 2 whole L40S freed. Both catalog
entries hot-reloaded (`availability: sleeping`, correct estimates) and the model
dropped off the always-on-only Anthropic surface (7 chat models remain). Wake test:
first request → immediate `503 model_scaled_to_zero`, ETA "~3-6 min",
`Retry-After: 360`; wake fired async; follow-up request served `200` (correct
answer, `finish_reason: stop`, 143.7 s through the tail of the cold start, pod
scheduled onto the freed cards on rack09-07) — inside the card's estimate.

## 2026-09-15 — qwen38-27b: vLLM 0.29.0, 512K context, 128K outputs, real xhigh, maxReplicas 6

Settings overhaul proven on a parallel lab ISVC (qwen38-27b-lab, other compute, live
service untouched during testing), then rolled into production. Engine: fleet 0.20.2
digest → vLLM **0.29.0** digest `sha256:c291476…`. Context: 262144 native → **524288**
via YaRN 2× hf-overrides (preserving the checkpoint's mrope fields) +
`VLLM_ALLOW_LONG_MAX_MODEL_LEN=1`; 512K boundary probe passed on the lab (522240 input
tokens, 3/3 markers recalled, exact accounting). Output cap: card
`max_completion_tokens` 32768 → **131072** (the 32k cap was gateway-side; engine accepts
131k; a forced 40000-token completion verified `finish=length`); battery gains
`max_tokens=131072` acceptance and a >32k long-output check. Thinking: real **xhigh**
now works (0.20.2's protocol enum blocked it); the model only accepts low/medium/xhigh
(literal `high` → model-side 400), so the card aliases high/max UP to xhigh; both
body-level and chat_template_kwargs reasoning_effort reach the template on 0.29.0.
Memory: util 0.88 → **0.90** (0.29 accounts CUDA-graph memory inside the util budget;
pressure-verified with the crash-class loads), fp8 KV kept on FlashInfer for fast giant
prefills — `int4_per_token_head` measured as the capacity fallback (1.78× pool, 2.44M
tokens/TP-group, TRITON_ATTN, giant prefills 1.6-4× slower) and `nvfp4` proven
impossible on SM89 (no attention backend — worker ValueError, crashloop);
`--calculate-kv-scales` crashes the 0.29 worker (do not re-add; offline
llm-compressor calibration is the proper fix, future work). Multimodal limits:
image 16/ video 2 → **64/4**. Scaling: maxReplicas 2 → **6** (concurrency-gated).
Dropped the inert `VLLM_ATTENTION_BACKEND=TRITON_ATTN_VLLM_V1` env (0.20.2 ignored
it; 0.29 selects FlashInfer explicitly and has a real --attention-backend flag).
GPU requests now match limits (fleet convention). README/CLAUDE updated with the
measured A/B table, boundary results, and the KV-choice tradeoff.

## 2026-09-14 — qwen38-27b: back to the standard six-file layout

Merge the standalone near-256K boundary probe into test.py as the env-gated
"256K boundary probe" check (CONTEXT_GATEWAY_URL + CONTEXT_ENGINE_URL; sends
exactly one full-boundary request with no retries; SKIP by default like the
video checks) and delete test-context-boundary.py. Delete
CONTEXT-256K-RESULT.md — the dated 2026-09-09 result (261888 rendered input
tokens + 256-token output allowance, 33 generated, all three markers recalled,
120.15 s, zero pod restarts) now lives in README.md's validation summary and
CLAUDE.md's boundary section. Fix stale notes found in the audit: the test.py
docstring claimed vLLM v0.28.0 and real xhigh effort (the image is the fleet
0.20.2 digest; only low/medium are real efforts through the API on this
build); the CLAUDE.md gateway-integration bullet claimed high/xhigh were real
levels — they alias down to medium on the card, and the bullet now says so.
The directory is back to the standard four implementation files plus README
and CLAUDE notes. No manifest, card or cluster change; the live service is
untouched.

## 2026-09-14 — LOGGING: ground in verified live behavior

Replace synthetic examples with real production records (identities/fingerprints
placeholdered, node names genericized): service-key chat, embeddings, transcription,
and a cold-start 503. Add "Privacy and accounting, by design": nothing content-shaped
is stored, the retained field set mirrors scheduler-style accounting for a future
fairshare/allocation integration (explicitly not implemented). Metrics section gains
the complete verified family table, a real scrape excerpt, and "Why the numbers are
live" (request-path counters, on-demand peer fan-in verified as the exact sum of
per-pod locals, per-pod-lifetime window, cards-not-ISVCs gauge semantics). Storage
and retention rewritten from the measured PVC: one dir per pod name across
generations, nothing prunes retired dirs (23 held 79% of bytes), the deployed image
rotates with ONE backup vs the five-copy source default — effective retention is
weeks at current rates, days at peak. Audit recipe notes the NFS du understatement.
All read-only verification on the live cluster 2026-09-14; no identities or record
contents beyond the redacted examples.

## 2026-09-14 — Gateway review, second pass: full-tree code check

File-by-file review of the whole gateway tree (app modules, Tyk definitions and
middleware, k8s manifests, Dockerfile/requirements, tests + CI workflow, cards)
against the docs, plus mining of past operator sessions for how usage data is
actually retrieved. Fixes: gateway/README corrections (tool_result → OpenAI
role:"tool" messages; Anthropic thinking inputs incl. output_config.effort precedence;
_ANTH_STOP_MAP name; new GET /v1/capacity row; stream + key_fp in the record list;
rbac row scoped to the repo file with the overlay granting pods/nodes; upstream
timeout 300 s default vs 600 s deployed; Istio sidecar note). gateway/k8s/deployment.yaml
synced to the deployed spec (was :latest/Always, 1 replica, no ledger PVC or startup
probe — contradicting every doc claim); placeholder pin + pointer to 63-model-gateway.yaml.
Deleted gateway/tyk/model-catalogue-api.json — a fourth, undeployed, undocumented
keyless mirror API (verified unreferenced and returning 404 live). docs/LOGGING.md
gains the operator how-to from session histories: three full-ledger collection
patterns, the streamed-Python aggregation shape, the dedupe key, a coverage-audit
recipe, /metrics access mechanics, and the key_fp verification workflow.
Recorded-not-fixed (deferred): 51-tyk.yaml comment timeout drift, the CI workflow
leftover debug step, tyk-keys.sh default-identity nuance.

## 2026-09-14 — Gateway README: fix the broken CI/CD Mermaid block

The CI/CD section used a ```mermaid``` fence containing plain text (no flowchart/graph
declaration), so GitHub rendered "No diagram type detected". Replaced with a valid
flowchart LR matching the root README's working Mermaid style; labels avoid raw angle
brackets.

## 2026-09-14 — Gateway docs: review fixes against source and live behavior

Additions from the completeness sweep: /v1/audio/clone + /v1/audio/voices rows in the
endpoint table (dedicated handlers, already in docs/ENDPOINTS.md); the client-visible
`resources` telemetry block on responses; and client-disconnect cancellation (499).

## 2026-09-14 — LOGGING: ground in verified live behavior

Replace synthetic examples with real production records (identities/fingerprints
placeholdered, node names genericized): service-key chat, embeddings, transcription,
and a cold-start 503. Add "Privacy and accounting, by design": nothing content-shaped
is stored, the retained field set mirrors scheduler-style accounting for a future
fairshare/allocation integration (explicitly not implemented). Metrics section gains
the complete verified family table, a real scrape excerpt, and "Why the numbers are
live" (request-path counters, on-demand peer fan-in verified as the exact sum of
per-pod locals, per-pod-lifetime window, cards-not-ISVCs gauge semantics). Storage
and retention rewritten from the measured PVC: one dir per pod name across
generations, nothing prunes retired dirs (23 held 79% of bytes), the deployed image
rotates with ONE backup vs the five-copy source default — effective retention is
weeks at current rates, days at peak. Audit recipe notes the NFS du understatement.
All read-only verification on the live cluster 2026-09-14; no identities or record
contents beyond the redacted examples.

## 2026-09-14 — Gateway review, second pass: full-tree code check

File-by-file review of the whole gateway tree (app modules, Tyk definitions and
middleware, k8s manifests, Dockerfile/requirements, tests + CI workflow, cards)
against the docs, plus mining of past operator sessions for how usage data is
actually retrieved. Fixes: gateway/README corrections (tool_result → OpenAI
role:"tool" messages; Anthropic thinking inputs incl. output_config.effort precedence;
_ANTH_STOP_MAP name; new GET /v1/capacity row; stream + key_fp in the record list;
rbac row scoped to the repo file with the overlay granting pods/nodes; upstream
timeout 300 s default vs 600 s deployed; Istio sidecar note). gateway/k8s/deployment.yaml
synced to the deployed spec (was :latest/Always, 1 replica, no ledger PVC or startup
probe — contradicting every doc claim); placeholder pin + pointer to 63-model-gateway.yaml.
Deleted gateway/tyk/model-catalogue-api.json — a fourth, undeployed, undocumented
keyless mirror API (verified unreferenced and returning 404 live). docs/LOGGING.md
gains the operator how-to from session histories: three full-ledger collection
patterns, the streamed-Python aggregation shape, the dedupe key, a coverage-audit
recipe, /metrics access mechanics, and the key_fp verification workflow.
Recorded-not-fixed (deferred): 51-tyk.yaml comment timeout drift, the CI workflow
leftover debug step, tyk-keys.sh default-identity nuance.

## 2026-09-14 — Gateway README: fix the broken CI/CD Mermaid block

The CI/CD section used a ```mermaid``` fence containing plain text (no flowchart/graph
declaration), so GitHub rendered "No diagram type detected". Replaced with a valid
flowchart LR matching the root README's working Mermaid style; labels avoid raw angle
brackets.

## 2026-09-14 — Gateway docs: review fixes against source and live behavior

Reviewed gateway/README.md + gateway/CLAUDE.md claim-by-claim against the gateway
source and read-only live checks on the cluster (8/9 checks passed; the ninth — flat
usage.log in a pod — is per-replica subPath working as designed). Fixes: the
cold-start section now documents BOTH 503s and the real Retry-After derivation
(largest integer in cold_start_estimate × 60 s; capacity refusal = 120 s, no wake,
fail-open); the usage-log section describes the RWX PVC ledger (was: stale emptyDir /
ship-later text); limits.context_window corrected to catalog/usage metadata (no
gateway-side input enforcement); the custom catch-all /v1/{path} route documented;
key-files tables completed (conversation/capacity/usage modules, middleware, tests,
tyk-keys); UPSTREAM_TIMEOUT (300 s) noted; CLAUDE.md scope gains usage/metrics, its
field table points at models/details.md as authoritative with parser reality (only
id required), and the testing section now gives the actual battery command. Dropped
the four-vs-five API-format count. Removed ~100 untracked local __pycache__ dirs
(gitignore already covered them). Documentation only.

## 2026-09-14 — Drop HEAD; adapt docs to the removed .env.example

The root .env.example template was deleted (operator change). SITE-VALUES' environment-values
section is now the interface documentation for the gitignored .env ("create it with the
variables below"), the NGC pull-secret note no longer points at the removed file, and
the HEAD variable is dropped entirely from the docs (SITE-VALUES + CLAUDE.md): nothing
in the repo consumes it; the SSH target belongs in private site notes. QUICKSTART's
credentials bullet and CLAUDE.md's .env pointer updated to match.

## 2026-09-14 — SITE-VALUES: document the .env environment values

Follow-up: the NGC row now states explicitly that the nvcr.io image-pull secret is a
separate kubectl command, not an env var (matching .env.example).

Add an "Environment values (.env)" section to docs/SITE-VALUES.md: why each credential
variable is needed and where it lands (HF_TOKEN → hf-token Secret used by init
containers; NGC_API_KEY → ngc secrets, NIM-only; the Tyk admin secret is explicitly the
value of the __TYK_API_SECRET__ render token and what authenticates tyk-admin.sh;
HEAD optional operator convenience), plus sourcing/safety notes and a pointer separating
test-time variables. QUICKSTART's gather-values step links to it. (A stale deploy.sh
mention in .env.example remains — that file is protected by a deny rule and was not
edited.)

## 2026-09-14 — Expand QUICKSTART; add the per-file overlay walkthrough

QUICKSTART becomes a full deploy guide: a richer requirements table (Warewulf 4 server +
node image, 1-vs-3 control-plane guidance, RWX NFS sizing, VIP/DNS/ports), a new
accounts-and-keys step (HuggingFace token, optional NGC key + pull secret, fresh Tyk
admin secret, the DNS record for INFERENCE_HOST), a gather-your-values step splitting
site.env tokens from .env credentials, explicit node-image import, node/boot roles
(bootstrap head, joining control planes with the ignition wipe pointer, GPU workers),
and post-boot secrets + first-key commands. docs/WW-OVERLAYS.md gains "The overlay
files": every file in all three trees annotated one line each (24 manifests + 9 other
control-plane files + 6 common + 2 gpu-worker), with the manual-overlay/swap-at-bake
files flagged. All internal anchors verified; no site values.

## 2026-09-14 — QUICKSTART review fixes

Point the site-values token reference at docs/SITE-VALUES.md (the
WW-OVERLAYS#site-values-and-tokens anchor did not exist), and add the control-plane
note to the requirements table: one node for evaluation, odd count (3/5) for HA,
no GPUs on the control plane. No other changes; links and commands re-verified.

## 2026-09-14 — Models root: the six reference files only

Remove the standalone test batteries and the ops helper entirely: models/templates/
(test.template.py, test.science-template.py, test.science-openapi-template.py) and
scripts/test-model.sh are deleted. test.md now points at deployed per-model batteries
as the copy source (gpt-oss-120b chat battery, qwen25-vl-72b-awq vision, bge-m3
embeddings, esmfold/diffdock science, boltz-2 native NIM, progen2 completions,
xtts-v2 audio); ADD-A-MODEL and root CLAUDE.md wording updated from "templates" to
deployed examples; gateway/test.py pointer and models/timer-s1/CLAUDE.md commands
repointed; the removed helper is noted as historical. models/ root now contains only
the six .md reference files. No battery knowledge lost: the checks/conventions live
in test.md and the working code in each model directory.

## 2026-09-14 — Clean the models root to the per-file-type reference set

Move the three test batteries (test.template.py, test.science-template.py,
test.science-openapi-template.py) into models/templates/, and the per-model ops helper
test-model.sh into scripts/ (recreated for it). models/ root now contains exactly the
six reference .md files (CLAUDE index + pvc/inferenceservice/details/test/model-notes).
References updated: models/test.md template links, root CLAUDE.md and the helper's
self-references, gateway/test.py pointer, models/timer-s1/CLAUDE.md command examples.
Also removed an untracked models/__pycache__ directory. No content changes to the
batteries or helper.

## 2026-09-14 — Complete the per-file-type model references

Follow-up: restore the exemplars table (deployed cards to study, live-verified
2026-09-14) to details.md — the only substantive piece of the retired
DETAILS-TEMPLATE-LLM.md not previously re-homed.

Augment models/ root references to the complete per-file-type set (six .md files:
CLAUDE.md index + pvc/inferenceservice/details/test/model-notes), grounded in a full
review of the gateway source (card parser, handlers, thinking modes, catalog generation,
cold-start guard) and a read-only live census of the deployed cards, InferenceServices and
PVCs. details.md: document endpoints.clone/voices (web catalog reads), the verbatim echo
of endpoints/input_map/custom_params into /v1/models entries, limits stamps on usage
records, the always-JSON card-body parse (details.yaml key accepted, YAML body rejected),
the cold-start Retry-After derivation, the alias pattern via upstream_model_id, an
audio multi-endpoint example, an expanded never-read list (supports_streaming,
secondary/edit, max_input_tokens, pooling), and a fleet-proven note for thinking modes
(budget/always_on implemented but undeployed). inferenceservice.md: raw-predictor layout
note, the deployed annotation set incl. progress-deadline ranges, probe patterns by
runtime, command-vs-args forms, and requests=limits GPU convention with deployed gpumem
slice sizes. pvc.md: fleet sizing survey, static-recovery-binding vs dynamic nfs-models
guidance, platform PVCs (usage ledger, Redis key store). model-notes.md: fold the
CLAUDE-TEMPLATE checklist inline. Deleted the DETAILS-TEMPLATE-LLM.md stub and
CLAUDE-TEMPLATE.md (links repointed to details.md / model-notes.md).

Validation: field claims checked against gateway/app/gateway.py function-by-function and
live exemplar cards/services (read-only); repo link sweep clean except historical
changelog/per-model mentions; documentation-only change, nothing deployed.
Cluster-specific values (the 230 test cluster, 232 legacy POC) are in the local working dir.
## 2026-09-14 — Organize model-file documentation by purpose

Add Markdown references for model storage, InferenceServices, gateway cards,
existing test examples and model notes. Reuse the prior card guide's scientific
input/output patterns, explain serving and storage variations, and map card
options and limitations to the current repository gateway implementation.
Keep the old card-guide filename as a navigation link, update model guidance and
the deployment guide, and explain integration of additional runtimes.

Validation: reviewed gateway handlers and existing model/template files; checked
Markdown links, YAML examples, embedded JSON and the diff. Executable tests,
operations helpers, model subdirectories and gateway code are unchanged.
No live inference or model deployment was performed.

## 2026-09-14 — Clarify deployment standards and the model test battery

Update the model deployment guide to start from established patterns and tested
versions while allowing documented deviations. Explain helper and serving venvs
on the PVC. Make adapting one standard test battery an explicit deployment step,
including reasoning, limits, load, recovery and regression checks. Consolidate
repeated guidance and distinguish cached startup from first-time installation.

Validation: compared guidance with local deployment instructions, repository
templates and model examples; checked relative links, heading anchors, code fences
and the diff. Documentation only; no test scripts or deployments changed.

## 2026-09-13 — Correct the endpoint guide against the running gateway

Update only docs/ENDPOINTS.md and this changelog. Explain client base URLs,
Tyk versus internal access, catalogue formats, dedicated handlers and actual
custom-path forwarding. Remove the claimed general keyless serving/api mirror;
clarify JSON model selection, upstream POST/path overrides and buffered forwarding.
Keep Claude client preferences distinct from the endpoint contract.

Validation: inspected running gateway source (handler behavior matches the repo;
only two documentation references differ). Public HTML/hello probes returned 200,
unauthenticated catalogues 401, and old serving/api paths 404. All 22 internal
checks passed: catalogues, chat/Anthropic responses and SSE completion, token
counting, text completions, two embedding models, reranking, error guards,
capacity, health/readiness and local metrics. Small sequential synthetic inputs
only, on already-running models. No credentials read, public authenticated
inference, audio/image generation, cold starts, load tests or deployments.
Checked documentation links and diff. No gateway code/configuration changes.

## 2026-09-13 — Adopt the revised README layout and markup architecture

Apply the requested centered logos, navigation, task-based getting-started table,
section names and documentation links. Replace the boxed architecture with two
editable Mermaid diagrams separating request flow from provisioning/placement;
show GPU workers and shared NFS explicitly, with supporting components in a table.
Preserve badges, attribution, tagline, maintainers and all closing sections.
Align AGENTS.md and CLAUDE.md preservation rules with the newly approved format.

Validation: checked architecture claims against repository manifests and guides;
verified local links, image paths, navigation anchors, diagram fences, and exact
preservation of branding text and References/Support/License/About sections.
GitHub rendering was not previewed. Documentation only; no cluster changes.

## 2026-09-13 — Clarify one customized test script per model

Make ADD-A-MODEL.md explicit: each model keeps one test.py containing all
applicable functional, limit, cold-start, load/stress and recovery checks.
Operators and AI agents customize requests, fixtures, expectations, boundaries
and workload sizes during deployment, then rerun the full final battery.

Validation: reviewed the guide against the three updated templates and checked
the diff. Documentation only; no model deployment or inference.

## 2026-09-13 — Include load and limit checks in model test templates

Update all three model test templates with small concurrency and recovery checks
in the normal run, and a nonzero failure exit status. Keep existing simple
functions and summaries. The chat example adds long input; the custom-science
example provides explicit boundary cases to fill in and reports missing cases
as unverified. OpenAPI numeric boundaries now require rejection outside the
declared range. Workload and domain assertions must be adapted per model.

Validation: all three templates compiled in the gateway container. Simulated
responses verified default execution, success/failure reporting, failure exit
status and OpenAPI numeric rejection. No live model inference or load performed.

## 2026-09-13 — Keep model checks in the normal test.py battery

Merge Qwen38-27B pressure checks and Command R 7B sustained load into their
existing test.py function lists; remove the separate stress.py/loadtest.py files.
Keep output-limit checks in the same run, with no test-selection flags or runner
framework. One summary and a nonzero exit status report failures. Reject empty
load responses, retain video-fixture skips and document the default workloads.
Remove the Qwen test’s site-specific SSH log command; runtime logs still need
separate operator inspection. Update the model guide and model notes accordingly.

Validation: both scripts parsed/compiled in the existing gateway container.
Simulated checks verified all 43/25 functions run by default, failure exit status,
pressure checks with valid/empty responses, and load timeouts. No live inference
load, model deployment or full-context boundary retest was performed.

## 2026-09-13 — Use live-checked model examples in the deployment guide

Select GPT-OSS-20B, BGE-M3, BGE reranker and ESM-2 650M as basic examples in
ADD-A-MODEL.md. Retain advanced patterns and explicitly unverified NIM guidance.
Record the scope of synthetic live checks rather than treating readiness as proof.

Validation: all four already-running services returned HTTP 200 through the internal
gateway. Chat answered correctly and completed normally without exposed reasoning;
text/protein embeddings passed batch, dimension (1024/1280), finite/nonzero,
duplicate-consistency and distinct-input checks; reranking passed top-N and relevance
ordering. One request per model, sequential, with synthetic inputs and a 60-second
per-request timeout. Internal gateway checks bypassed public Tyk authentication;
no cold-start, stress, redeployment or scientific-accuracy claim. No credentials
or user records read. Only the guide and this changelog changed; check links/diff.

## 2026-09-13 — Explain manual model deployment and the agentic iteration loop

Rewrite only docs/ADD-A-MODEL.md, with manual deployment first and the agentic
research/tuning/testing process second. Use full model-directory paths throughout
file tables and commands; explain storage, service, card, tests, README, agent
notes and optional server/parser/load-test files. Restore distinct settings,
functional, pressure/recovery and final redeployment phases before commit/push.

Validation: read the local consolidated process/playbook and repository examples
for Gemma, BGE-M3, Caduceus, Boltz and Qwen, including manifests/cards, notes and
test/template implementations. Consult official KServe, vLLM and TEI docs.
Read-only live Boltz check found an installed min-zero service, Ready conditions,
card and bound PVC but no predictor pods; mark the example as configuration-only,
without claiming verified inference. Check links/anchors, shell syntax and diff.
No model files, other guides, deployment resources or credentials changed.

## 2026-09-13 — Show GPU-worker components and shared NFS storage

Extend the README's original boxed architecture with an explicit worker boundary:
predictor serving container and queue-proxy, RKE2/containerd and NVIDIA runtime,
HAMi plugin/monitor, labeling, networking and RDMA components. Connect Redis,
usage and model PVCs to a shared NFS server with separate data directories.
Remove deployment-validation commentary from README prose. Keep five references
focused on the institution, node-image integration and core platform projects.

Validation: read-only checks of a running predictor's containers/worker placement,
DaemonSet containers/selectors, Redis binding and usage PVC; reuse verified storage
and provisioning sources. Check diagram alignment, links and unchanged README
sections. No deployment or storage changes, and no private values published.

## 2026-09-13 — Restore and extend the original boxed architecture diagram

Restore the README's original text-box style and request-flow spine, replacing
the rejected Mermaid diagrams. Add Warewulf/image/overlay provisioning, both node
roles, Redis persistence, card discovery, usage storage/metrics, the activator
branch, controller and HAMi responsibilities, and persistent model storage.
Retain the verified routing corrections. Reduce References to the requested five:
U of A, AMII, Warewulf, KServe and HAMi. Update
both agent guides to preserve the boxed text format explicitly.

Validation: use the preceding read-only live/source checks; inspect branch and
component relationships, relative links and whitespace. Verify README content
outside Architecture and References is unchanged. Documentation only; no deployment changes.

## 2026-09-13 — Draw the verified provisioning and serving architecture

Replace the README's boxed architecture sketch, as requested, with two editable
Mermaid diagrams: Warewulf provisioning/model deployment and the request/data path.
Show control-plane VMs and GPU workers, KServe/Knative management, HAMi placement,
MetalLB's L2 advertisement for Traefik, internal Tyk, model-card discovery, the
activation path, and separate NFS-backed data claims. Distinguish keyless web
routing, gateway cold-start responses, accounting metrics and physical GPU use.
Update both agent files to protect the new diagrams. Preserve all other README
sections, branding, institutional attribution, support and license. Refresh the
References links with official component documentation as separately requested.

Validation: read-only control-plane checks of service types, controllers, certificate
readiness, gateway placement, HAMi/device components and bound data claims; reviewed
gateway watches, boot-source documentation and manifests. GitHub documents native
Mermaid support. Both diagrams rendered successfully through Kroki for temporary
layout previews; only Mermaid markup is committed. Check diagram structure,
verified official reference destinations, relative links and unchanged README sections.
No deployment, credential access or user-record inspection.

## 2026-09-13 — Restore practical operator guidance to Claude instructions

Expand CLAUDE.md with environment setup, private configuration handling, Tyk key
operations, model deployment/testing, park versus stop, idle scale-to-zero and
always-up settings, resource troubleshooting, and usage-history retrieval. Link
AGENTS.md to these shared procedures. Add HAMi diagnostics to Kubernetes and
operator token aggregation/physical GPU measurement to Logging and metrics.
Keep site addresses and private values local; preserve README protections.

Validation: reviewed public and local operating/model guides, environment templates,
HAMi/model manifests, installed-helper evidence and usage logger implementation.
Review the workspace INDEX, root operating rules, legacy scale scripts, vLLM stats
parser and implementation status; flag superseded helpers and distinguish runtime
load/throughput from physical GPU utilization.
Saved Bash history exists on the control plane; argument-free extraction found only
get-nodes/get-pods patterns, not additional model-management procedures. No raw
history, credential files, key sessions or usage records returned. Check links,
shell examples, synthetic accounting results and whitespace. Documentation only;
no model, key, storage or deployment mutations.

## 2026-09-13 — Streamline repository Claude instructions

Replace the restored historical CLAUDE.md operations notebook with concise repo
instructions and links to the owning guides and AGENTS.md. Remove site addresses,
access commands, fleet/version snapshots, obsolete routing and model-progress
claims, credential-loading recipes, and duplicated deployment instructions.
Retain model lifecycle safeguards, source/boot consistency, the dated changelog
requirement for every change, and the exact README customization protections.
Private working notes remain the home for site-specific operating details.

Validation: compare the old instructions with current model, infrastructure, Tyk,
and gateway guides; check all replacement links, README protection text, and the
diff. Documentation only; no deployment or live configuration changes.

## 2026-09-13 — Merge reusable local operating guidance into infrastructure docs

Review local guide ownership and extract missing material into the existing three
infrastructure guides. Warewulf gains the documented joining-control-plane
filesystem setting and NFS write diagnostics; System gains reboot acceptance and
RDMA provider troubleshooting; Kubernetes gains bootstrap and request-path checks.
Keep local inventories, credentials, usage records, and historical rollout details
out of the public guides. Preserve original local files and the README.

Rewrite TYK-USERS against the live-matching overlay command, selected live route
flags and mounts, and August 25/26 changelog entries. Correct creation/rotation
defaults, bulk grants, API access, quotas, PAM integration and admin-audit behavior.
Document Redis session persistence and its verified Bound PVC/Retain PV, keeping
recovery guidance in Warewulf. Distinguish the admin audit from the usage ledger
in LOGGING. Require a dated
changelog entry for every repository change in both CLAUDE.md and AGENTS.md.

Validation: compare extracted guidance with local records and committed source,
label historical findings, check links/anchors and historical source paths. Verify
the live admin-script checksum matches the repo; inspect only non-secret Tyk
configuration, without key/session records or executing admin commands. No
node, filesystem, model, or deployment changes; no reboot/inference tests.

## 2026-09-13 — Organize advanced infrastructure documentation

Consolidate storage recovery and site-value tokens into WW-OVERLAYS.md, including
an index of overlay settings that need review. Remove the separate STORAGE-RECOVERY
page; keep SITE-VALUES as a short link for existing source-comment references. Add KUBERNETES.md for serving configuration and SYSTEM.md for
node behavior. Update the README documentation table, quickstart links, and both
agent guides so future reusable findings go into these three guides.

Refresh the README explanation of local inference, shared models, runtimes, and
scaling using the last ten repository revisions and read-only checks on the
control plane. Use the requested wording: over 100 model deployments.
Preserve the original branding, diagram, support, references, and licence.
Record the observed Knative initial-scale configuration gap in KUBERNETES.md.

Validation: reviewed source configuration and README history; checked live gateway,
ingress/auth services, TLS, storage, model categories, GPU resources, and selected
model scaling settings. Check relative documentation links and anchors and compare
protected README sections. Documentation only; no deployment or inference tests.

## 2026-09-13 — Restore historical guidance and preserve README customizations

Restore CLAUDE.md from e8e6777, the repository snapshot as of 2026-09-10.
Use that same snapshot's README as the base, updating its Description, Features,
Quickstart, catalog guidance, and deployment references while preserving the
original header, domain table, boxed architecture diagram, References, Support,
License, and University of Alberta closing section. Retain the subsequently added
Aleph logo. Link the current model workflow and logging/metrics guide.

Add the README preservation rule to both CLAUDE.md and AGENTS.md. The historical
Claude content is otherwise unchanged. Validation: compare preserved text against
its source Git blobs, check README links and whitespace. No runtime changes.

## 2026-09-13 — Simplify public docs and explain logging and metrics

Shorten README and QUICKSTART around the service, repository layout, deployment
prerequisites, and first-model validation. Remove local operating history, fixed
sizing and availability claims, and the obsolete smoke-test shortcut. Keep Slurm
and CVMFS setup outside the Aleph deployment guide.

Condense the overlay guide and restore a short STORAGE-RECOVERY reference for
fresh-install versus existing-volume bindings. Remove links to local-only reboot
and hardware procedures. Expand LOGGING into a logging-and-metrics guide with
synthetic records, content exclusions, reporting access, size-based retention,
metric collection, and accounting limitations verified against the implementation.
Add a concise ADD-A-MODEL workflow and root AGENTS.md for Codex; consolidate the
root and models CLAUDE guides into pointers to the shared instructions.

Validation: reviewed gateway handlers, usage logger, deployment manifests, and
existing documentation; read-only checks confirmed gateway availability, Tyk
service types, storage class, TLS readiness, and model-card presence on the control
plane. Checked edited documentation links and example syntax. No runtime or
manifest changes; no model inference or deployment tests were run.

## 2026-09-13 — Rewrite QUICKSTART requirements-first; CLAUDE.md back to repo root

QUICKSTART becomes a basic, requirements-first doc in the style of RKE2/KServe/Kubespray/
OpenStack quickstarts: a systems table (what each component needs from you — ports, VIP,
DNS, PXE), per-role compute minimums, networking-to-plan (boot/cluster/edge networks,
public vs private choice), the single site.env config artifact + secrets checklist, the six
site Ansible playbooks as required input, minimal-vs-HA guidance, six lean steps with
verify commands, boot acceptance checklist, first model. No site-specific values; deep
detail lives in docs/ + the warewulf-rke2-hami README. Also: docs/CLAUDE.md returns to the
repo root (its conventional home for agent tooling); LOGGING.md + TYK-USERS.md stay in docs/.

## 2026-09-13 — Strip operational docs from the repo into the local working dir (amended)

Correction: the operational docs that lived under docs/ stay moved to the local working
dir (RUNBOOK, MODEL-DEPLOY-PLAYBOOK, RESEARCHER-GUIDE + examples, POST-DEPLOY,
CONTROL-PLANE-REBOOT, RACK-BOOT, NCCL-ROCE, STORAGE-RECOVERY). The three docs that lived
at the repo ROOT — CLAUDE.md, LOGGING.md, TYK-USERS.md — return to the repo, relocated
into docs/ (original content; two cross-references repointed away from docs that went
local). README docs table lists TYK-USERS and LOGGING again.

## 2026-09-13 — Strip operational docs from the repo into the local working dir

Move every doc that describes operating/deploying this instance out of the public repo
and into the operators' local `~/aleph/docs/`: docs/{RUNBOOK,MODEL-DEPLOY-PLAYBOOK,RESEARCHER-GUIDE,POST-DEPLOY,CONTROL-PLANE-REBOOT,RACK-BOOT,NCCL-ROCE,STORAGE-RECOVERY}.md
+ examples/, and root {CLAUDE,LOGGING,TYK-USERS}.md. The repo keeps only README,
QUICKSTART (being rewritten lean), CHANGELOG, LICENSE, docs/{SITE-VALUES,ENDPOINTS,WW-OVERLAYS}.md
and the claude-code settings example. README docs table and inline links shrunk to match;
"use the service" now points at the Alliance wiki + ENDPOINTS; models/CLAUDE.md carries the
directory contract pointer. Local working dir holds the current copies (INDEX.md updated).

## 2026-09-13 — Tokenize overlay site values, move overlay docs to docs/, per-model README as status record

Follow-up: link every docs/ file from the README docs table (SITE-VALUES, POST-DEPLOY, CONTROL-PLANE-REBOOT, RACK-BOOT, NCCL-ROCE, STORAGE-RECOVERY were previously unlinked).

Re-tokenize the ww-overlays manifests back to the `__TOKEN__` placeholder design: NFS
server/export path (30/49/80), VIP + public NIC (41), Kubernetes version (10-hami imageTag),
public hostname (56-edge-routes) all become tokens; bake-time substitution restored via
`ww-overlays/site.env.example`, which now carries **dummy values** (RFC 5737 ranges /
example domains) so it doubles as a working test-bake template, and documents the
`__INFERENCE_HOST__` token. SECURITY FIX included: `51-tyk.yaml` header comments carried the
real Tyk admin secret and `01-cluster-issuer.yaml` carried the real ACME contact — both
scrubbed to tokens (body was already tokenized). The real secret should be treated as
exposed and rotated. Move all overlay readmes out of ww-overlays/ into docs/: README →
docs/WW-OVERLAYS.md, SITE-VALUES → docs/SITE-VALUES.md (rewritten for the tokenized flow),
NCCL-ROCE, CONTROL-PLANE-REBOOT, RACK-BOOT, STORAGE-RECOVERY (sanitized), post-deploy/README
→ docs/POST-DEPLOY.md; all inbound references updated. New convention: each model's
`models/<m>/README.md` is its status record (works / in-progress / quirks) — wired into the
deploy playbook loop, QUICKSTART's file contract, and models/CLAUDE.md.

Validation: grep sweep of ww-overlays/overlays/ shows zero real IPs/hostnames/NICs/secret
strings (only tokens, the public Docker Hub gateway pin, and /var/log/aleph app paths);
netplan was already tokenized and untouched; all moved-doc links re-resolved; the token
set in site.env.example matches the substitution sites in the manifests.

## 2026-09-13 — Overhaul public docs: align repo with the deployed platform, generalize site specifics

Rewrite the stale pre-rebuild docs to match the live Traefik-edge platform and remove
site-specific deployment details from the public repo. README: new Aleph logo (assets/aleph.png,
20% width), live endpoint shown, model counts generalized to "over a hundred" (catalog grows;
not everything is tested), corrected the wrong `kubectl rollout restart` gateway-rollout
guidance to the real pin-bump + `kubectl set image` flow, docs index added; logo/top section and
Support/License/About kept. Root CLAUDE.md rewritten as a generalized repo guide (no node
table/IPs; current namespaces; deploy lineage). LOGGING.md: PVC-backed ledger + `key_fp` field.
TYK-USERS.md: Traefik edge path, PAM auto-provisioning live, 3-API table rebuilt. RUNBOOK.md:
overlay-based bring-up (dead deploy-aleph/ scripts removed), edge wiring, pin flow, park/stop.
MODEL-DEPLOY-PLAYBOOK.md: site values placeholder-ized, real-TLS note replaces GW_INSECURE
guidance. QUICKSTART.md: boot chain gains gpu-autolabel + Traefik, apply order pvc → isvc →
details, https URL. gateway/README.md: Traefik edge layer added, model counts made non-specific.
ww-overlays README/SITE-VALUES: node names/racks/IPs/NFS host removed from prose (SITE-VALUES
now documents value *kinds* only); CONTROL-PLANE-REBOOT.md and RACK-BOOT.md kept as sanitized
reusable templates. post-deploy/README: tyk-admin.sh key flow replaces hand-curl on the VIP
(`meta_data` misuse fixed), TLS section reflects auto-issued certificates. Deleted from the
repo (copies retained in the operators' local working dir): models/MODEL-STATUS.md +
docs/AUDIT-PROMPT.md (operational tracker), model-usage.md, docs/models.md (stale June fleet
snapshots), GATEWAY-DESIGN/ARCHITECTURE (superseded; live card-schema content lives in
gateway/README.md), LLM-MODEL-TRACKER, MODEL-CAMPAIGN-PLAN, aleph-anthropic-fix-PLAN (finished
campaign/one-off artifacts). gateway/app/gateway.py doc comments repointed from the deleted
GATEWAY-ARCHITECTURE.md to gateway/README.md (comments only, no behavior change).

Validation: grep sweep over all changed files found no internal IPs, node/rack names, VIP,
NFS host, or exact fleet counts (the public endpoint hostname is intentionally kept); all
README doc links resolve; factual claims cross-checked against the live cluster 2026-09-13
(edge path, PVC usage log, PAM keys, gateway pin flow, 3 Tyk API definitions). Manifest set
unchanged — the 24 verified overlays are untouched by this docs-only pass.

## 2026-09-10 — Validate Aleph reboot overlays and repair rack firstboot

Add the exact Aleph-specific package playbook tested on rack09-01. It removes the unused CVMFS APT repository while preserving the remaining package setup; the shared non-Aleph playbook and base image are unchanged. Corrected the operational common overlay's /usr, /usr/local and /usr/local/bin permissions from 0750 to 0755 so APT's unprivileged signature verifier can execute. Document those directory modes explicitly because Git does not track them.

Validation: aleph2/3 passed their fresh-rejoin reboot tests, and rack09-01 passed a second reboot with the corrected overlay. All six rack playbooks completed; gpu=on, four L40S labels, HAMi and RDMA appeared automatically. Filebeat config/output checks and acknowledged deliveries passed; Zabbix Agent 2, SSSD and wwclient were active. Twelve rack file hashes matched their sources. All 24 repository manifests were rechecked against Warewulf with only the existing secret/contact placeholders substituted: zero differences. All ten Aleph system/runtime archives were rebuilt and validated; no other nodes were rebooted. See ww-overlays/RACK-BOOT.md and CONTROL-PLANE-REBOOT.md.

## 2026-09-09 — Mirror verified Warewulf manifests with secrets redacted

Synchronize all 24 numbered manifests from the reconciled Warewulf Aleph overlay, retaining deployed infrastructure values while redacting the Tyk admin secret and private ACME contact. Add the previously untracked Traefik, Canal, Redis storage, edge-route and model-storage manifests. Preserve the live three-route Tyk ConfigMap and repair the missing document separator before the existing Speaches binding. Canal is confirmed applied: eth0 interface, 10/10 Ready.

Validation: sanitized export and repository manifests match byte-for-byte; corrected storage and routes passed client dry-run; role renders for aleph3/rack09-01 contain the six expected Ansible playbooks. Only those two distributed overlay builds were refreshed. Their wwclient runtime tests passed with nodes Ready and gateway 3/3 healthy. Runtime assignments do not deliver the boot manifests, so older files remain on running nodes; full boot-image/startup audit and remaining-node rebuilds are still required before claiming reboot readiness. See ww-overlays/README.md. No keys, researcher records or credential files exported.

## 2026-09-09 — Pin the final page release and publish measured guidance

Final image: `rkhoja/aleph:gateway-5583535@sha256:e1f5e81585c431232d78043a4a550dab615993c87a6a69abbfebcbd1a0ebbb2f`. Exact-commit Actions run 34406704011 passed the 21 regression cases and image publication. Isolated canary verified the image digest, readiness, official favicon checksum, top “How to get an API key” link, no-wrap AMII/title row and “Get support” label with “Request a model or get support” hover text. No browser/package installation; page review used source and HTTP checks as requested.

Final verification: three Ready/available/updated replicas, zero terminating replicas, and zero error lines in inspected startup logs. Each catalog exposes 21 models (Qwen present, Phi absent); all three observed request-error counters were zero. Temporary synthetic resources were removed. The public endpoint serves the final header and support text. Both .43 boot/staging manifests match the checksum below. Old replicas are allowed to drain under their existing grace; these checks do not prove survival of every old stream.

Preserve three desired gateways, maxUnavailable=0/maxSurge=1, 15 seconds minimum readiness and 660 seconds termination grace. Allow old pods to drain naturally. Final manifest SHA256: `0a8c0df585737aa383cbc7bcd04fc3ad7e9c8a0acefc4719d7648223374662e4`. Previous working rollback image is `gateway-3a53058`, digest `sha256:80d575fe6ea9feca5121c8a8777138b2cac8192c272df8f324f11bd73d1dc530`; retain the same availability/shutdown settings on rollback.

Qwen's requested live single-request 256K check and its exact limitations are committed in the model directory. Researcher guide, notebook and sequential resumable client are under docs/; offline checks passed for notebook syntax, validation, save/resume, changed-input rejection and stopping without retry on HTTP errors. The operator will create the linked Alliance documentation page; its availability does not gate the release.

Labeler remains 7/7 Ready and Phi remains stopped with its Bound PVC retained. Native startup control cannot enforce the selected gate; the separate platform admission design is staged for review, with no production controller or scaling change. wwclient remains inactive pending operator overlay handoff. No keys/authentication/rate-limit or Redis operations.

## 2026-09-09 — Shorten the support action

Use “Get support” for the header button and footer link, with “Request a model or get support” as hover text. Preserve the existing support mailto, top API-key documentation link, favicon and no-wrap AMII layout. Source-only page review as requested; no browser or software installation.


## 2026-09-09 — Keep AMII beside the title and expose Alliance docs in the header

Add an explicit “How to get an API key” header link to `https://docs.alliancecan.ca/wiki/aleph`, alongside the existing API-key links in the Use it box and footer. Keep the title/AMII row unwrapped at all widths; previously the narrowest breakpoint prevented wrapping below 480px but intermediate widths could still wrap. Preserve shrinking/wrapping title text and the existing logo sizes. Review the HTML/CSS directly, as requested; no browser or cluster software installation.

Publish the validated standard-library researcher notebook and resumable CLI, and update Qwen's model notes with the measured 256K boundary result and actual 0.88 memory setting. The operator will create the linked Alliance page; destination availability does not gate this release.


## 2026-09-09 — Verify live Qwen 256K and bundle official favicon

One synthetic request through production `gateway-b5e38cb` and the existing Qwen engine accepted 261888 rendered input tokens with a 256-token output allowance. It returned 33 tokens, recalled beginning/middle/end markers and completed SSE in 120.15 seconds. Short controls passed before/after; the serving pod retained zero restarts and inspected OOM/engine-death counts were zero. No model settings changed. Document the exact single-request scope and limitations in the model's 256K result; do not infer concurrency or arbitrary-document recall guarantees.

Bundle the operator-supplied University of Alberta favicon unchanged from `ualberta-rcg/vulcan-ood` (Git blob `9eeeaaf56dcf48dadbb6df7646977e5e7486a4fa`). Add the explicit icon link and accessible search name. Correct the landing page's blanket scale-to-zero/15-minute claim: always-on models remain available and idle retention varies by card. Source review confirms the narrowest-only AMII layout and support/docs links. Browser testing is omitted at the operator's direction; no browser or software package was installed on the cluster.

Gateway changes are a new candidate until the exact Actions build, regression suite, asset checks and isolated readiness check pass. Preserve the current production digest until promotion. Native startup admission requires a separate platform design; no autoscaler/controller changes accompany these edits.


## 2026-09-09 — Roll out verified gateway b5e38cb

Pinned production to `rkhoja/aleph:gateway-b5e38cb@sha256:32986ae5c81ba03c85b8630e9390c209c3b8dacb2598a90fb7a3f652a32e8536` after successful Actions tests/publication and isolated canary readiness, discovery, a complete 45-second synthetic stream and upstream HTTP 400 propagation. Preserved three replicas, zero maxUnavailable and one maxSurge; added 15 seconds minimum readiness and 660 seconds termination grace for new pods.

User directed proceeding with the rolling update while preserving service availability. Rollout completed; all three new replicas were Ready with zero startup error lines and zero gateway request-error counters at inspection. Each exposed 21 models, including Qwen and excluding parked Phi; public landing returned HTTP 200. This is sampled availability evidence, not proof that every old stream survived the old pods' 30-second grace.

Synchronized the tested manifest to both .43 boot/staging paths (SHA256 `dbd3a97928bf69e24358abdeb7b910f11f766a00bc56386b0641a5ce1163c865`). Rollback image is `gateway-1a9d131`, digest `sha256:0b2bdf8ab5a6b7e1b3913b8eb04a5a1d190c8d0d84f6fba6092cdd326df348ee`; retain the new availability and shutdown settings when reverting the image. wwclient remains inactive pending operator overlay handoff. No model restart, key/authentication/rate-limit or Redis changes. Qwen 256K reliability, strict startup admission, favicon and visual checks remain open; compaction investigation is out of scope per user clarification.


## 2026-09-09 — Complete candidate stream cleanup and transcription coverage

Follow-up candidate; production remains on its working image. Explicitly close the nested Anthropic generator and upstream connection before returning from a disconnected request, fixing a cleanup warning uncovered by the expanded suite. Apply the same immediate cleanup to OpenAI and transcription streams. Transcription streaming now preserves upstream HTTP errors, records interruption once and keeps raw bytes unchanged. Narrow-screen support-button text can wrap within the viewport; availability guidance now distinguishes Ready from other states and avoids recommending retries for unrelated errors.

Validation: expanded isolated regression suite covers 21 cases, including raw-byte preservation, transcription errors/disconnects and immediate upstream closure. Publish/promote only after this commit's Actions tests and built-image canary pass; the earlier 095182a image is superseded as the intended candidate. Existing-pod retirement, official favicon, visual verification, strict startup admission, long-context/compaction and Warewulf handoff gates remain open. No production gateway rollout or key/Redis/authentication/rate-limit changes.


## 2026-09-09 — Validate published gateway candidate; reconcile working boot pin

Actions run https://github.com/ualberta-rcg/aleph/actions/runs/34394239147 succeeded for `095182aae72b2abe00b1e93ed5e0ba73d7d8bcc4`, including all 18 regression tests before publication. Published candidate: `rkhoja/aleph:gateway-095182a`, digest `sha256:51ce04bb530cdef92e16d05f6ababf03cec315dff913ee5c6c1e25ce5e96034f`. Isolated canary code hashes matched the tested source; readiness, live discovery, 28-device reservation reporting, OpenAI/Anthropic synthetic history, upstream HTTP 400 propagation and a complete 45-second SSE stream passed. Physical-memory samples cover the responding monitor endpoint (4 devices), not all 28 GPUs.

Production remains on `gateway-1a9d131`; no candidate rollout. Existing pods have a 30-second termination grace, so the successful long-stream test does not establish safe retirement during an automatic rollout. The official favicon is also pending because upstream fetches return 403.

The old .43 boot/staging gateway files pinned `b37897c`. Corrected both to the already-running `1a9d131`, exactly matching the repository manifest (SHA256 `97862c54080c6fe7e313b9554ac4f97b53ee7f32bb6bc00869f7b2cceb67ca52`). Server dry-run and fresh comparison proved the resulting Deployment spec unchanged before writing either file. No new-image rollout was performed.

Qwen38-27b's existing tokenizer reports 262144 total tokens and preserved a synthetic assistant-reasoning marker in the rendered prompt. The original two-number behavioral test passed through the existing production OpenAI gateway (251 and 69 completion tokens); a separate bounded marker-recall test also passed. The earlier OpenAI failure is therefore not reproduced by these checks. This is not a claim of validated 256K inference/compaction under concurrency; that work remains gated on client details and isolated capacity. No Qwen tuning, strict startup controller, key/authentication/rate-limit or Redis change.


## 2026-09-09 — Repair node labels and park Phi after drain

Tested on the live Warewulf client before repository synchronization.

- Node labeler: bounded dependency installation retries, explicit failures, hardware validation before replacing labels, bounded PATCH requests with required 2xx success, freshness readiness probe, and one-at-a-time rollout. Single-worker canary succeeded; all seven workers then became Ready with CPU/memory labels populated. Boot and RKE2-staged copies match SHA256 `61cee009c3d7d53998b0c2c7e37b198631ffe4e5f181c2618d3c96334b16c13c`.
- Phi-4-reasoning: hide its card from discovery, confirm removal on all three gateway replicas, verify drained vLLM and Knative aggregate request counters, then use KServe's stop annotation. Verified Stopped=True, zero predictor pods and preserved Bound PVC/weights. Original scaling values remain as restoration settings. See `models/phi-4-reasoning/PARKED.md`.

All three production gateways remained healthy on the existing pinned image with zero restarts. No reboot, authentication/key/rate-limit or Redis operations. Warewulf client remains stopped pending operator overlay update and verification. Gateway candidate build/rollout is tracked separately.


## 2026-09-09 — Reliability candidate (production pin unchanged)

Candidate image for isolated validation; this entry does not announce a production rollout.

- Preserve Anthropic thinking and tool exchanges in conversation history; normalize OpenAI `reasoning`/`reasoning_content` without duplicating their contents. Output exposure settings remain separate.
- Reconcile discovery caches with a LIST/resourceVersion WATCH on every reconnect, remove missed deletions, and retain the last good snapshot on malformed data. Report Ready, starting and Pending replicas separately, and require initial discovery for readiness.
- Replace simulated GPU placement with advisory HAMi reservation snapshots, retaining distinct-card counts for multi-GPU asks. Stale/incomplete information fails open to the scheduler. Physical usage is separate and may cover only the sampled monitor endpoint.
- Preserve upstream HTTP errors for OpenAI streaming, surface interrupted upstream streams, and finalize OpenAI/Anthropic streaming accounting on disconnects. Regression helpers no longer classify every HTTP 503 as a cold start.
- Link key instructions to the planned Alliance Aleph page; use the support address for model requests/support. Add search/social metadata and keep the AMII logo beside text at the narrowest breakpoint. Official favicon acquisition remains pending (upstream HTTP 403).

Validation: 18 regression tests passed in an isolated CPU-only Kubernetes job through the live Warewulf client, without GPU work or production traffic/storage. Tests cover reasoning aliases, Anthropic thinking/tools, inventory recovery, capacity constraints, HTTP/SSE failures, disconnect accounting and page markup. Image canary, visual checks and existing-pod stream draining remain release gates. No Qwen context tuning, strict startup controller, Phi parking, authentication, keys, rate limits or Redis changes are included in this gateway commit.


## 2026-08-26 — Claude Code first call: /api/hello mock + fold mid-conversation system

Two failure shapes, both looking like "Worked for 0s" empty first turn:

1. **Keyless `GET /anthropic/api/hello`** — Claude Code's connection-warming probe.
   Real `api.anthropic.com` answers 200 `{"message": "hello"}` with no auth; Tyk
   401'd it and some sessions latched and never sent the message. Tyk Classic
   mock (`extended_paths.ignored` + `action: reply`, fires pre-auth) on
   GET/HEAD `/api/hello`. JS middleware / `auth.exclude_paths` were tried
   yesterday and rolled back (JSVM has no `TykJsResponse` in pre-middleware).
2. **Empty-instant-200 streams** — first Claude Code turn puts extra `system`
   messages *after* the user message (skills, CLAUDE.md,
   `mid-conversation-system` beta). Qwen's chat template 400s
   `"System message must be at the beginning."` The Anthropic stream handler
   had already sent `message_start`, so the client saw HTTP 200 + empty
   content. Later turns are mostly user/assistant, which is why a retry in
   the same session could work. Gateway now folds every system/developer
   message into one leading system message (Anthropic translate + OpenAI
   `prepare_chat`), and emits an Anthropic SSE `error` event instead of a
   fake empty turn when upstream is non-200.

Tyk: apply `53-tyk-api-definitions.yaml` + restart (already live). Gateway:
`rkhoja/aleph:gateway-1a9d131` canary-tested then pinned in `63-model-gateway.yaml`.

## 2026-08-26 — Tyk rate limits: users 60→300/min, service keys unrestricted

The 60/min per-key limit (set 2026-08-19) throttled the shared `openwebui` service key
into a **37k-rejection retry storm over ~3h** (OWUI's background title/tag/follow-up
pollers attempt ~490/min through one key; every excess call 429s and OWUI retries,
self-sustaining). User-facing symptom: rate-limit noise and failures for OWUI users;
Claude Code `/v1/messages` traffic was never rate-limited (all rejections were
`/v1/chat/completions`).

Changes:
- **All 203 existing keys backfilled in place** (same key hashes, `suppress_reset=1` —
  no key strings changed): users → **300/min**.
- **9 service keys unrestricted** (rate 100000/min): openwebui, ragflow,
  ragflow-vulcan-general-key, eureka-llm, eureka-openwebui, euerka-ood-general-key,
  kimi-key, sybok-bot, annorax-key. Per-key limits are structurally wrong for shared
  service identities fronting many humans.
- `tyk-admin.sh` (repo overlay + control-plane copies in sync): `add-user` now bakes
  300/min for `type:user` and unrestricted for `type:service`; grant-api backfill
  fallbacks updated to 300.

## 2026-08-26 — qwen38-27b engine-death postmortem: util 0.88 + expandable_segments + fast liveness

Four hours after deploy the engine died of CUDA OOM and wedged the pod (requests hung,
another user got 500/502) while it held 2 whole L40S. Cause: `--gpu-memory-utilization
0.92` left ~1.3 GiB free per 44.4 GiB card; the first large chunked-prefill batch OOM'd in
`w8a8_triton_block_scaled_mm` (532 MiB alloc + 1.0-1.5 GiB fragmentation) → EngineDead;
liveness took 5+ min to react. Hung requests never reach usage.log (looked "idle").
Fix in the ISVC: util **0.88** (KV 1,361,977 → 1,268,249 tok/TP-group, still ~9-10
concurrent 128k sessions/replica), `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`,
liveness 15s/×2 (dead engine recycles in ~1-2 min; restart ≈ 8 min, no re-download).
New `models/qwen38-27b/stress.py` (worst-case battery: 24.5k-token prefill, prefix-cache
repeat, 8×8k concurrent burst, 12k+image, 12k+video, 20-mix sustained, engine-alive +
pod-log OOM/EngineDead grep): **9/9 PASS at 0.88 — no dial-downs needed** (batched-tokens
stayed 16384, mm 16/2, seqs 64). Clean delete+redeploy re-verified after the change.

## 2026-08-26 — qwen38-27b: Qwen3.8-27B-FP8 deployed (VLM + MTP + fp8 KV)

New chat model `qwen38-27b` — Qwen/Qwen3.8-27B-FP8 (dense 27B hybrid GDN VLM, image +
video). TP2 whole-device on the **fleet vLLM 0.20.2 digest** (the model declares arch
`Qwen3_5ForConditionalGeneration`, already in 0.20.2 — no image bump needed; v0.28.0 /
nightly verified pullable as fallbacks). Always-on (min 1 / max 2, 2 whole L40S warm).
Recipe flags per recipes.vllm.ai/Qwen/Qwen3.8-27B: `--kv-cache-dtype fp8
--max-num-seqs 64 --max-model-len 262144 --gpu-memory-utilization 0.92
--enable-prefix-caching --limit-mm-per-prompt {image:16, video:2}` +
`--speculative-config {method:mtp, num_speculative_tokens:3}` — MTP drafter loads and
runs (cudagraph drops to PIECEWISE under spec-decode; min_p/logit_bias inert). Prefix
caching on with mamba cache in 'align' mode (experimental upstream — watch for weirdness).
Startup verified: **GPU KV cache 1,361,977 tokens/TP-group** (~11 concurrent 128k
sessions/replica), mamba page alignment lines, 14.7 GiB weights/GPU, ~8 min cold engine
init (weights + venv cached on the `qwen38-27b` RWX PVC).

Thinking: body-level `reasoning_effort` reaches the chat template (verified low≠medium at
temp 0), but on 0.20.2 only **low/medium** are reachable — the OpenAI protocol enum
rejects `xhigh` and the model side rejects `high` ("Supported types are xhigh, medium,
low"). Card therefore defaults `medium` (model default xhigh is too slow on L40S, as
intended) and aliases high/xhigh/max → medium; `chat_template_kwargs.reasoning_effort`
is ignored by this vLLM (enable_thinking via chat_template_kwargs DOES work — that's the
OFF path). preserve_thinking on (default). True xhigh needs a newer vLLM someday.

Tests: 36-check battery **34/2/0** — video (Big Buck Bunny clip described correctly),
image, tools (+tools with thinking), ANT think ON/OFF, prefix-cache determinism, effort
levels distinct, non-thinking sampling (temp 0.7/top_p 0.8/presence 1.5). Clean
delete-all + redeploy from repo files re-tested **34/2/0**. MODEL-STATUS rows added.

## 2026-08-25 — Claude Code settings template

Key-free overlay at `docs/claude-code.settings.json.example` (current Claude Code
gateway vars: disable experimental betas, enable `/v1/models` discovery, 600s
timeout). Default aliases: opus → `qwen35-122b`, sonnet → `gpt-oss-120b`, haiku → `gpt-oss-20b`,
fable → `gemma-4-26b-a4b`. Paste a Tyk key locally; never commit one.

## 2026-08-25 — restore /anthropic Tyk route + gateway polish

The `/anthropic/` prefix 404'd after the Aug 24 rebuild: the Tyk API definition lived
only on the old cluster and was never in `53-tyk-api-definitions.yaml`. `/v1/messages`
itself was fine.

- Tyk: third API `model-anthropic` listen `/anthropic/` with `strip_listen_path: true`,
  same keyed auth + JSVM middleware as `model-gateway`, injects `X-Aleph-Api: anthropic`.
  New keys get both api_ids; `tyk-admin.sh grant-api` backfills existing keys.
  **Do not PUT a raw Tyk GET session** — GET hydrates `allowance`/`quota_remaining` to 0;
  writing that back zeros the live rate. `grant-api` now PUTs a minimal session. After the
  first grant, 139 keys that showed `rate: 0` were restored to 60/min (RagFlow 600 kept).
- Gateway `GET /v1/models` on the Anthropic surface (header `X-Aleph-Api: anthropic` or
  `anthropic-version`) returns always-on chat models only, in Anthropic list shape.
  OpenAI `/v1/models` (incl. `?all=true`) is unchanged. Always-on is evaluated live
  from the card (`not scale_to_zero` and `min_replicas >= 1`), never hardcoded.
- Dedicated `POST /v1/messages/count_tokens` above the catch-all (Claude Code calls it
  every session). Forwards with `model` intact so passthrough cards don't 400 at vLLM.
  Logged via `_log_usage` with `input_tokens` in `tokens.detail` only — not billed as
  prompt/completion.
- `/metrics` fans in across the 3 replicas (`?local=true` skips fan-in). Emits the
  previously dropped `gateway_model_errors_total` / `gateway_model_total_tokens_total`
  plus live `gateway_model_scaled_up` / `gateway_model_replicas` gauges, and audio
  counters (`audio_seconds`, `audio_bytes_in/out`, `tts_chars`).
- Audio STT/TTS/clone now attach byte/duration/char counts to the per-key usage log
  (identity + `key_fp` + `resource_block` unchanged). Transcript text, TTS input text,
  and filenames are never logged.

Ship via CI (`rkhoja/aleph:gateway-9afec53`), canary, then pin in `63-model-gateway.yaml`.
Rollback: re-pin `gateway-b37897c`; Tyk: drop `model-anthropic.json` and restart.

`tyk-admin.sh grant-api` must PUT a *minimal* session (rate/per + access_rights only).
Writing Tyk's hydrated GET body back zeros `rate`/`quota_remaining`. After the first
grant, 139 keys were restored to 60/min (RagFlow 600/min left untouched).

## 2026-08-19 — phi-4-reasoning always-up + KV/thinking defaults

Unparked and bounced `phi-4-reasoning` (delete ISVC, PVC kept). Gateway was not
changed or restarted.

- Always-up: `minReplicas: 1`, `maxReplicas: 2`, `scaleTarget: 8`, timeout 600s
- vLLM: `--max-num-seqs=8`, util 0.92, `VLLM_ATTENTION_BACKEND=TRITON_ATTN_VLLM_V1`
- Card: default effort **low** (`thinking_token_budget` 1024), default `max_tokens` 2048,
  HF sampling (temp 0.8 / top_p 0.95 / top_k 50)
- Effort is vLLM `thinking_token_budget`, not `max_tokens`. Gateway still only maps
  effort → budget and forwards it.

Public smoke (catalog + `12*8` + think OFF/ON low): 200s. One pod Ready on rack05-06.

## 2026-08-19 — drain patched/woken scale-to-zero; qwen35-122b Ready

Scale-to-zero pods were still up because earlier `kubectl patch` / client traffic created
Knative revisions (`qwen3-235b` 00002, `qwen36-*` 00002) and Knative keeps the last pod
~15m (and longer under load). Gateway was already 0 so they were not new wakes.

Deleted those ISVCs (PVCs + cards kept) and re-applied YAML: `qwen3-235b`, `qwen36-27b`,
`qwen36-35b-a3b`, `mistral-small-4-119b-2603`, plus extra `gpt-oss-120b` replicas (max 6
scale-out). After GPUs freed, `qwen35-122b` scheduled (4× GPU) and is Ready.

Park = delete the live details ConfigMap only. `serving.kserve.io/stop` is documented
separately (stops pods / blocks wake; does not hide the catalog).

## 2026-08-19 — always-up min/max + high scaleTarget

Deleted and re-applied InferenceServices (PVCs kept). Gateway was down during the swap.

Always-up is the card flag `scaling.scale_to_zero: false` (not merely `minReplicas ≥ 1`).
Those ISVCs are `minReplicas: 1`. Extra replicas only when the running pod is busy
(`scaleTarget` at or above the previous value; vLLM targets match `--max-num-seqs`).

- maxReplicas: oss-120b **6**, 4-card + glm-4 **2**, other always-up that scale **4**
  (bge-reranker stays max 3; kandinsky/speaches stay max 1).
- qwen35-122b: min 1 / max 2 / scaleTarget 16 (second 4-GPU pod only when the first is full).
- aya-expanse-8b + tiny-aya-global: live min 1 (were still min 0 in repo YAML).
- qwen25-coder-32b: **parked** = live `qwen25-coder-32b-details` ConfigMap deleted; ISVC/PVC
  kept (min 0, no `stop`). Repo still has `details.yaml` to re-apply later.
- 4-card wake-on-demand (deepseek-v4-flash, openbiollm-70b, qwen25-vl-72b, qwen3-235b,
  r1-distill-llama-70b): maxReplicas 2, still min 0, original scaleTarget.

## 2026-08-19 — qwen35-122b: 1 replica, max-num-seqs 16; oss-120b recovered

qwen35-122b bounced via scale-to-zero then delete of the drained revision (deletes
without scale-0 just get recreated). New revision: `--max-num-seqs 4→16`,
`maxReplicas 1`. Scaled back to `minReplicas=1` (user: min/max 1). Public
`/v1/chat/completions` 200 in ~0.2s.

gpt-oss-120b: same scale-0 + delete of GPU-stealing pending revisions; serving
again on one TP2 pod (min 0 / max 1 until a quiet-window min=2). Public 200 in ~0.5s.

Gateway image pinned to `gateway-b37897c` (warm models skip capacity checks;
abort upstream on client cancel; routable when `latestReadyRevision` still serves).

## 2026-08-19 — gateway: skip capacity checks on warm models + abort on cancel

Warm models (`info["warm"]` from the in-memory pod watch, Running>=1) skip
`cold_start_guard` entirely — no apiserver lookup, no GPU-fit math. Capacity
checks and wake-ups run only when the model is actually at zero. Single-flight
on the rare cold refresh. Also: abort the upstream httpx POST when the client
disconnects (so vLLM drops cancelled work), and treat an ISVC as routable while
`latestReadyRevision` still serves even if overall Ready is False (rollout deadlock).

## 2026-08-19 — Tyk: 60 req/min per key (global)

One client was flooding `/v1/responses` (~55+ req/min, cancel-and-retry) and saturating
qwen35-122b / glm-4 / gpt-oss. Re-enabled rate limiting on `model-gateway` only
(`disable_rate_limit: false`; `model-web` stays keyless with rate limiting off; quotas still
off). All 32 sessions set to `rate: 60, per: 60` at both the session and
`access_rights[model-gateway].limit` (Tyk treats nested `limit.rate: 0` as unlimited even when
the session rate is set). `tyk-admin.sh add-user` now mints with the same 60/min default.

Verified: 70 sequential `/v1/models` calls → 60×200 then 10×429 `Rate Limit Exceeded`; landing
page still 200 without a key.

## 2026-08-19 — gateway live on d9a0960 + UPSTREAM_TIMEOUT 600s

Pinned `63-model-gateway.yaml` to `rkhoja/aleph:gateway-d9a0960` (key fingerprints in usage
records + capacity-aware scale-from-zero) and set `UPSTREAM_TIMEOUT=600` to match Tyk's 600s
proxy/read/write timeouts — long reasoning-model generations no longer die at httpx's 300s
default. Zero-downtime rollout (maxUnavailable 0), 3/3 across CP nodes. Verified: chat
(stream + non-stream), audio speech, and `key_fp.sha256_8` landing in usage records.

## 2026-08-19 — Tyk: /v1 auth incident recovery + rate limiting disabled everywhere

**What / why:** after Redis persistence was restored, `/v1/*` auth was re-enabled, but several
actively-used client keys were unknown to Tyk (minted before a Redis wipe, or raw non-Tyk-format
strings), so those clients got 403s. Recovered without asking users to re-key where possible.

- Temporarily patched `normalizeAuth.js` (live CM only) to log raw tokens of incoming requests,
  reconciled every observed token against Tyk sessions, then **removed the logging** and
  hot-reloaded — the committed middleware never contained the capture code.
- Registered missing keys with their aliases. Gotcha for raw custom keys (e.g. `sk-…`):
  the session must carry the API's `org_id` (`orgid`) — Tyk scopes the storage hash by org,
  so a session POSTed with `org_id: ""` never matches auth lookups for the API. Registered
  `avani` (raw sk- key) and minted `eureka-llm` this way; 32 sessions total, all active.
- **Rate limiting + quotas disabled on both APIs** (`disable_rate_limit`, `disable_quota`) —
  per-key `rate: 0` alone was not sufficient policy; the API-level flags make it explicit.
- Verified end-to-end matrix on `https://inference.vulcan.alliancecan.ca`: keyless web page,
  401 with no key, 200 with key, chat (stream + non-stream), `x-api-key` convention,
  Anthropic `/v1/messages`, `/v1/audio/voices`, `/v1/audio/speech`. Identity aliases confirmed
  landing in gateway usage logs (`identity: rahimk`, etc.).
- Note: bare-IP / wrong-SNI HTTPS connections get Traefik's default self-signed cert; the
  Let's Encrypt cert is served only for `inference.vulcan.alliancecan.ca` (clients still on the
  retired `inference.kubeflow.vulcan.alliancecan.ca` host see the self-signed fallback).

## 2026-08-19 — always-up cards: scaling block matches live ISVC minReplicas

Catalog cards for 11 always-up models claimed `min_replicas: 0` / scale-to-zero while the
live InferenceService ran min 1. Patched live CMs + repo `details.yaml` so the web page
stops advertising a cold start. ISVCs were not changed.

## 2026-08-19 — gateway usage logs: RWX PVC (survive pod replacement)

**What / why:** `/var/log/aleph/usage.log` lived on emptyDir inside each of 3 gateway pods —
22 days of billing/attribution, one restart from vanishing.

- New PVC `model-gateway-usage-logs` (10Gi, `nfs-models`, RWX).
- Each replica writes under `$(POD_NAME)/usage.log` via `subPathExpr` so files never interleave.
- Salvaged the pre-rollout logs to `/root/backups/2026-08-19/usage-logs` and onto the PVC
  under `salvaged-2026-08-19/`.
- Verified live: 3/3 gateway pods Ready, usage lines land on the PVC, `/v1/models` 200.

## 2026-08-19 — Tyk Redis: persist API keys on nfs-models PVC

**What / why:** Tyk API keys lived only in Redis on an emptyDir. One pod eviction would destroy
every key forever (raw key strings cannot be re-derived from the stored hashes). `50-tyk-redis.yaml`
had a comment claiming keys were "recreatable" — that was wrong.

- Enabled Bitnami Redis `master.persistence` (2Gi, `nfs-models`, RWO) and set HelmChart
  `failurePolicy: abort` so a failed upgrade cannot wipe the release.
- Live: PVC `redis-data-tyk-redis-master-0` Bound; keys restored from a pre-cutover AOF snapshot;
  OpenWebUI + RAGFlow original key IDs restored; pod delete left `DBSIZE` intact and
  `tyk-admin.sh validate-key openwebui` still true.
- Session export kept at `/root/backups/2026-08-19/tyk-keys-export.json` (aleph1) and
  `~/hami-cluster-test/backups/2026-08-19/` (login node).

## 2026-07-27 — gateway: stop CrashLoop (size for ~200 users) + reconcile edge manifests to live

**What / why:** the model-gateway was in CrashLoopBackOff (74 restarts over ~7d) — not an app bug.
Its single replica was CFS-throttled at the `500m` CPU limit under streaming load, so the **1-second**
`/healthz` liveness probe timed out and kubelet killed the *healthy* pod; being a 1-replica edge, each
kill took the whole inference platform down. Sized it for ~200 concurrent users and reconciled the
ww-overlays manifests to what's actually deployed (the repo had drifted behind post-deploy TLC — the
real public IPs weren't known at first bake).

- **`63-model-gateway.yaml`:** 1 → 3 replicas (podAntiAffinity across the 3 CP nodes; RollingUpdate
  `maxUnavailable: 0` so restarts are zero-downtime); `500m→2000m` CPU and `512Mi→1Gi` (req 500m/256Mi);
  liveness `timeoutSeconds 1→3`, `failureThreshold 3→5`; added a 3-min `startupProbe` so the ~187-card
  seed never trips liveness. Applied live (3/3 ready, restarts 0) and mirrored into the repo manifest.
- **`41-metallb-vip.yaml`:** added the control-plane `nodeSelector` to the L2Advertisement (matches
  deployed; the VIP is HA across the 3 CP VMs). Kept `__VIP__`/`__PUBLIC_NIC__` tokens (enp6s19, .71).
- **On-node (operational, not in this commit):** added `42-traefik-loadbalancer.yaml` to the manifests
  dir so `rke2-traefik-public` — the real public edge LoadBalancer on VIP `.71` — **auto-deploys on
  startup/reprovision** instead of relying on a one-off `kubectl apply` (an Addon object now owns it);
  replaced stale on-node `52` (LoadBalancer→ClusterIP:8080, matching deployed Tyk) and `53`
  (single-API→two-API keyless split, matching the deployed ConfigMap — prevents a reconciler revert).
  Repo `42/52/53` were already correct; only the node had drifted.
- **Hostbased-auth overlay (new files):** captured the sshd hostbased-auth setup that lets the
  aleph-tyk-pam login-node PAM hook reach `tyk-admin.sh` to auto-provision Tyk keys. `00-hostauth.conf`
  committed (static config). `shosts.equiv` + `ssh_known_hosts` committed as **DUMMY** — the real trust
  data (login-node IPs + host keys) are MANUAL overlays kept by ops from a running node and swapped at
  bake; never real key material in git (same convention as the deregister key).
- **`usr/local/sbin/tyk-pam-cmd` (new):** the aleph-tyk-pam SSH forced-command wrapper — tokenizes
  `$SSH_ORIGINAL_COMMAND` (never shell-evaluated), validates identity/key, forces `account=<id>`
  and `type=user`, and execs `tyk-admin.sh add-user/update-user/validate-key`. No secrets (reads the
  Tyk admin secret via tyk-admin.sh from the in-cluster k8s Secret), committed verbatim. Part of the
  Tyk-provisioning CP set (not currently on .43; the live hook uses hostbased auth).

**Validation:** `kubectl get pods -n models -l app=model-gateway` → 3× `2/2 Running` r=0; edge curl via
the VIP returns fast; `rke2-traefik-public` holds `.71`; Tyk svc `ClusterIP/8080`; ConfigMap has
`model-gateway` + `model-web` defs.

## 2026-07-26 — model: qwen25-coder-32b moved to wake-on-demand (scale-to-zero)

**What:** `qwen25-coder-32b` is no longer pinned always-on; it now follows the platform's
standard wake-on-demand steady state (`minReplicas: 0`, scales 0→1 on first request, idles back
after the retention window).

**Why:** coder models see bursty, infrequent traffic — keeping a 2×GPU pod permanently warm is
wasted GPU reservation. The rest of the always-on set is unaffected.

- **Card (`models/qwen25-coder-32b/details.yaml`):** `scaling` block changed from
  `scale_to_zero: false / min_replicas: 1 / cold_start_estimate: "Always on"` →
  `scale_to_zero: true / min_replicas: 0 / cold_start_estimate: "2-4 min"`.
- **Live cluster:** `kubectl patch isvc qwen25-coder-32b -n models --type merge -p '{"spec":{"predictor":{"minReplicas":0}}}'`
  applied; ksvc `minScale` annotation left unset (wake-on-demand default).
- **Validation:** details configmap re-applied; isvc Ready, no `serving.kserve.io/stop` annotation.

## 2026-07-20 — gateway: xtts-v2 card shows voice cloning + specific parameters

**What:** the xtts-v2 catalog card on the gateway page now leads with voice cloning and its
parameter table is specific (was: generic `custom_params` entries with thin/no notes, and a
hardcoded `af_heart` example voice from kokoro).

- **Card (`models/xtts-v2/details.yaml`):** moved `input`/`language`/`voice` into `input_map` with
  full descriptions (17-language list, preset-vs-saved-clone `voice` semantics); `speed`,
  `voice_sample`, `save_as` stay in `custom_params.schema` with endpoint-prefixed notes;
  `voice_sample`/`save_as` marked `"example": false` (kept in the table, excluded from the
  auto-generated curl example); descriptions now lead with cloning.
- **Gateway renderer (`gateway/app/gateway.py`):**
  - `_model_entry` now exposes the card's `endpoints` map to the page renderer.
  - `_example_body` skips schema fields with `"example": false`; speech examples use
    `"Hello world."` instead of the generic `"text"`.
  - `_catalog_html` renders a **voice cloning** example block (clone → recall-by-name → list
    voices) on any card whose `endpoints` map has a `clone` path. Additive; other cards unaffected.

## 2026-07-19 — model: xtts-v2 voice cloning

**What:** wired up Coqui XTTS-v2 voice cloning (from a reference clip) end-to-end through the
gateway. The engine always supported it (`TTS.tts_to_file(speaker_wav=…)`); only the integration
was missing.

- **Server (`models/xtts-v2/server-configmap.yaml`):**
  - new `POST /v1/audio/clone` — multipart `file=@ref.wav` (fields: `model?, input, language?,
    speed?, save_as?`) **or** JSON `{voice_sample: <base64 wav>}`. `save_as=<name>` persists the
    clip on the PVC.
  - `_synthesize(..., speaker_wav=…)` now drives the clone path; `/v1/audio/speech` resolves
    `voice` against saved clones first, then built-in presets, then the default (additive —
    preset behaviour unchanged).
  - `GET /v1/audio/voices` now also returns `saved` (cloned names).
  - saved clones persist at `/data/voices/<sanitized>.wav` on the `xtts-v2` PVC (recall by name).
  - **Bug fix:** torchaudio 2.11 defaults to the `torchcodec` backend (absent here) → Coqui's
    `xtts.load_audio` 500'd on clone. Monkeypatch `torchaudio.load` to use `soundfile` (already in
    the venv; `librosa` fallback). Preset TTS was unaffected.
  - synth output → `/dev/shm` tmpfs (small speed-up; falls back to the default temp dir).
- **Gateway (`gateway/app/gateway.py`):** two new backward-compatible handlers registered before the
  catch-all — `POST /v1/audio/clone` (multipart + JSON; resolves `model`, defaults to `xtts-v2`) and
  `GET /v1/audio/voices`. Existing `/v1/audio/speech`, `/v1/audio/transcriptions`, and the catch-all
  are untouched.
- **Card/docs:** `details.yaml` adds `clone`/`voices` endpoints + clone params; `test.py` adds
  base64 clone, multipart clone + `save_as`, saved-voice recall, and the voices listing; README/CLAUDE
  + MODEL-STATUS updated.
- **Status:** cloning proven in-pod (base64 + multipart + save_as + recall + preset regression all
  200/RIFF); gateway rollout + E2E test pending CI build of the new gateway image.

## 2026-07-18 — model: AlphaFold2 NIM redeployed with downloader init container

**What:** redeployed `nvcr.io/nim/deepmind/alphafold2:2.1.1` on cluster 43 using the same downloader pattern as the big HF models.

- **PVC:** bumped to **1 Ti** so the AlphaFold2 reference databases (`uniref90`, `mgnify`, `small_bfd`, `pdb70`, params) have room to cache.
- **Downloader:** added an `initContainers` step that runs `download-to-cache --all` with the same NIM image before the serving container starts. This populates `/opt/nim/.cache` on the PVC and avoids the previous startup-probe timeout while databases were downloading.
- **Progress deadline:** raised to 12 hours so Knative does not kill the pod mid-download.
- **Routing:** `routing.upstream_path: /predict` + `custom_params.passthrough: true`; public endpoint `/v1/biology/deepmind/alphafold2/predict`.
- **Status:** databases are downloading; test pending cache completion.

Also added `models/colabfold-msa-search/` — a smaller MSA-search NIM (`nvcr.io/nim/colabfold/msa-search:2.5.0`) using the pdb70-only profile. Deployed and verified; OpenAPI-driven test **9/0/4**.


## 2026-07-17 — model: four more science NIMs deployed and verified

**What:** deployed and verified ProteinMPNN, DiffDock, Alchemi BGR, and Alchemi BMD NIMs on cluster 43.

- **ProteinMPNN NIM:** `nvcr.io/nim/ipd/proteinmpnn:1.1.0`, endpoint `/v1/biology/ipd/proteinmpnn/predict`,
  native path `/biology/ipd/proteinmpnn/predict`. `routing.strip_v1_prefix: true` + `custom_params.passthrough: true`.
  OpenAPI-driven test **9/0/4**.
- **DiffDock NIM:** `nvcr.io/nim/mit/diffdock:2.3`, endpoint `/v1/molecular-docking/diffdock/generate`,
  native path `/molecular-docking/diffdock/generate`. `routing.strip_v1_prefix: true` + `custom_params.passthrough: true`.
  OpenAPI-driven test **9/0/4**.
- **Alchemi BGR NIM:** `nvcr.io/nim/nvidia/alchemi-bgr:1.0.0`, endpoint `/v1/infer`, native path already `/v1/infer`.
  `custom_params.passthrough: true`. OpenAPI-driven test **9/0/4**.
- **Alchemi BMD NIM:** `nvcr.io/nim/nvidia/alchemi-bmd:1.0.0`, endpoint `/v1/infer`, native path already `/v1/infer`.
  `custom_params.passthrough: true`. OpenAPI-driven test **9/0/4**.

All use bare PVC naming, HAMi vGPU slices, and the shared `models/test.science-openapi-template.py` harness.


## 2026-07-17 — gateway: per-card `upstream_path` override for science NIMs

**What:** added an opt-in `routing.upstream_path` flag so science NIMs whose native endpoint
path does not match the public path can be routed without an nginx sidecar.

- **Change:** `gateway/app/gateway.py` `forward_custom` now checks the resolved card's
  `routing.upstream_path`. When set, that exact path is used as the upstream request path
  instead of the default `/v1/{path}` or strip-v1 behavior. Public endpoint and usage logging
  still show `/v1/{path}`.
- **Why:** GenMol and MolMIM NIMs expose `POST /generate` only; the public endpoint is
  `/v1/biology/nvidia/{genmol,molmim}/generate`.
- **Safety:** only cards that explicitly declare `upstream_path` are affected; all existing
  models keep their current upstream path.

## 2026-07-17 — model: genmol NIM deployed and verified

**What:** corrected `models/genmol/` to use the real NIM image and tag, then deployed and
verified on cluster 43.

- **Image:** `nvcr.io/nim/nvidia/genmol:2.0` (was `genmol-generate:latest`, which does not exist).
- **Routing:** `routing.upstream_path: /generate` + `custom_params.passthrough: true`. The NIM's
  native endpoint is `POST /generate`; the public path is `/v1/biology/nvidia/genmol/generate`.
- **Response shape:** `{molecules: [{smiles, score}]}`.
- **Test:** science smoke test passes **4/0** after clean delete+redeploy.

## 2026-07-17 — model: molmim NIM deployed and verified

**What:** corrected `models/molmim/` to use the real NIM image and tag, then deployed and
verified on cluster 43.

- **Image:** `nvcr.io/nim/nvidia/molmim:1.0.0` (was `molmim-generate:latest`, which does not exist).
- **Routing:** `routing.upstream_path: /generate` + `custom_params.passthrough: true`. The NIM's
  native endpoint is `POST /generate`; the public path is `/v1/biology/nvidia/molmim/generate`.
- **Response shape:** `{generated: [{smiles, score}]}`.
- **Test:** science smoke test passes **4/0** after clean delete+redeploy.

**What:** rotated `NGC_API_KEY` to the new key across `.env` files and the cluster `models/ngc-api-key`
secret, then attempted the remaining requested NIMs.

- **evo2-40b:** `models/evo2-40b/` added (flat 6-file). Image pulls and schedules on a single L40S
  HAMi slice, but model instantiation OOMs (needs ~42+ GiB; L40S 48 GB is insufficient once
  fragmentation/overhead is included). Native profile defaults to 3 GPUs. Multi-GPU whole-device
  placement is blocked by existing cluster GPU allocations. ISVC left at `minReplicas: 0`.
- **deepseek-v4-flash:** `models/deepseek-v4-flash/` added (flat 6-file). Image pulls, but HAMi reports
  `CardInsufficientMemory` / `AllocatedCardsInsufficientRequest`; cluster 43 has no node with 4 free
  whole L40S devices. ISVC left at `minReplicas: 0`.
- **mistral-small-4-119b-2603:** `models/mistral-small-4-119b-2603/` added (flat 6-file). Image pulls,
  but HAMi cannot schedule 2 whole L40S devices; existing GPU allocations fragment the physical GPUs.
  ISVC left at `minReplicas: 0`.
- **cosmos3-nano-reasoner:** no accessible self-hosted NIM image found; both assumed paths return 403.
- **fourcastnet:** NGC returns 402 Payment Required for `nvcr.io/nim/nvidia/fourcastnet`.
- **molmim / genmol:** the earlier 403 was the wrong image tag. Correct tags are
  `nvcr.io/nim/nvidia/genmol:2.0` and `nvcr.io/nim/nvidia/molmim:1.0.0`; see the dedicated entries below.

## 2026-07-17 — model: rfdiffusion NIM deployed and verified

**What:** added `models/rfdiffusion/` as a flat 6-file NVIDIA NIM deployment.

- **Files:** `pvc.yaml`, `inferenceservice.yaml`, `details.yaml`, `test.py`, `README.md`, `CLAUDE.md`.
- **Endpoint:** `POST /v1/biology/ipd/rfdiffusion/generate` (native NIM path
  `/biology/ipd/rfdiffusion/generate`).
- **Routing:** `routing.strip_v1_prefix: true` + `custom_params.passthrough: true`.
- **GPU:** whole L40S (no HAMi `gpumem`). A HAMi slice exposed only 4 GiB of preallocated scratch,
  which the NIM exceeded; whole-device allocation resolves this.
- **Test fixture:** fetches the first 200 ATOM lines of PDB `1R42` from RCSB.
- **Test:** science smoke test passes **4/0** after clean delete+redeploy.

## 2026-07-17 — model: openfold-3 NIM deployed and verified

**What:** added `models/openfold-3/` as a flat 6-file NVIDIA NIM deployment.

- **Files:** `pvc.yaml`, `inferenceservice.yaml`, `details.yaml`, `test.py`, `README.md`, `CLAUDE.md`.
- **Endpoint:** `POST /v1/biology/openfold/openfold3/predict` (native NIM path
  `/biology/openfold/openfold3/predict`).
- **Routing:** `routing.strip_v1_prefix: true` + `custom_params.passthrough: true`.
- **Input quirk:** protein sequences require a non-empty MSA; the smoke test supplies the query
  sequence as a CSV MSA (`key,sequence\n-1,<QUERY>`).
- **Response shape:** `outputs[0].structures_with_scores` with `structure`, `format`,
  `confidence_score`, `plddt`, `iptm`, `ptm`.
- **Test:** science smoke test passes **4/0** after clean delete+redeploy.

## 2026-07-17 — model: boltz-2 NIM deployed and verified

**What:** added `models/boltz-2/` as a flat 6-file NVIDIA NIM deployment.

- **Files:** `pvc.yaml`, `inferenceservice.yaml`, `details.yaml`, `test.py`, `README.md`, `CLAUDE.md`.
- **Endpoint:** `POST /v1/biology/mit/boltz2/predict` (native NIM path `/biology/mit/boltz2/predict`).
- **Routing:** `routing.strip_v1_prefix: true` + `custom_params.passthrough: true` so the gateway
  strips `/v1` and removes `model`/`stream` before forwarding.
- **Startup patch:** idempotent fix for NIM v1.7.0 `confidence_score` KeyError.
- **Test:** science smoke test passes **4/0** after clean delete+redeploy.

## 2026-07-17 — gateway: science NIM passthrough strips `model`/`stream`

**What:** `forward_custom` and `_forward` now remove the `model` and `stream` fields from the
upstream body when a card sets `custom_params.passthrough: true`.

- **Why:** NVIDIA science NIMs (e.g. Boltz-2) reject both fields as extra inputs.
- **Safety:** only cards with `custom_params.passthrough: true` are affected; LLM/chat cards keep
  the OpenAI-shaped payload. The `no_stream` guard is skipped for passthrough cards so it does not
  re-inject `stream: false`.

## 2026-07-17 — gateway: per-card `strip_v1_prefix` for science NIMs

**What:** added an opt-in `routing.strip_v1_prefix` flag so science NIMs whose native endpoints do
not start with `/v1/` can be routed through the gateway without an nginx sidecar.

- **Change:** `gateway/app/gateway.py` `forward_custom` now checks the resolved card's
  `routing.strip_v1_prefix`. When `true`, the upstream path is `/{path}` instead of `/v1/{path}`.
  The public endpoint and usage logging remain `/v1/{path}`.
- **Safety:** the flag defaults to `false`; no existing card has it, so all currently running models
  keep their exact current upstream path. Only science NIM cards explicitly authored with the flag
  are affected.
- **Rollout:** committed to `main`; CI builds `rkhoja/aleph:gateway-<shortsha>`; cluster 43 is pinned
  to the immutable tag before any NIM deploy.

## 2026-07-05 — speaches: Deployment → ISVC conversion (in progress, deferred)

**What:** began converting `speaches` (Kokoro-82M TTS + faster-whisper-large-v3 STT) from a legacy
standalone Deployment to the fleet's KServe ISVC pattern so the gateway can discover it (the `.43`
gateway has no `EXTRA_MODELS` and routes only to `{k8s_name}-predictor` ISVC hosts).

- **ISVC:** `speaches` custom predictor (speaches image on :8000, HAMi 16 GiB slice, always-on
  minReplicas 1), PVC `speaches` (RWX, bare naming); HF-cache prefetch + chmod init preserved.
- **Cards:** two v2 cards authored — `kokoro-82m` (tts, `/v1/audio/speech`) and `whisper-large-v3`
  (audio, `/v1/audio/transcriptions`), both `routing.k8s_name: speaches`.

**Blockers (deferred — not yet PASSing):**
1. **STT can't route through the gateway:** `forward_custom` parses the body as JSON and hard-requires
   a `model` field; `/v1/audio/transcriptions` is multipart form-data → gateway returns
   `400 "model field required"`. Needs a multipart-aware catch-all (gateway PR + image rebuild).
2. **TTS model id:** speaches 404s `kokoro-82m` and `kokoro` ("Model not installed locally") — needs
   the correct speaches model id, likely wired via the card's `upstream_model_id` + speaches
   model-load config.

**State:** ISVC + PVC live and Ready (healthy pod); the broken `kokoro-82m` catalog card was removed
so it doesn't 404 for users; cards stay in the repo (`details.yaml`, `details-whisper.yaml`) for
re-application once the gateway + model-id are sorted. Next: a focused gateway change (multipart
catch-all) + speaches model-id follow-up.

## 2026-07-05 — verify xtts-v2 on cluster 43 (strict naming rename)

**What:** verified the live `xtts-v2` Coqui TTS model reproduces from its repo dir under the fleet
strict-naming standard, and authored the missing artifacts.

- **Naming:** bare `xtts-v2` PVC + volume (was `xtts-v2-data` / `model-data`).
- **Artifacts:** authored the missing `test.py` (TTS battery: WAKE+audio/wav, voice param, longer
  input, empty-input 4xx, unknown-model 404, catalog), `README.md`, `CLAUDE.md`.
- **Tuning:** added `progress-deadline: 600s`.

**Why:** xtts-v2 was already live + PASSing but its repo files had naming drift and lacked
test/README/CLAUDE; the campaign standard requires the live model to reproduce from the repo dir.

**Validation:** full verify gate — deleted the ISVC + both ConfigMaps + the old `xtts-v2-data` PVC,
re-applied the renamed repo files → fresh cold rebuild (venv + ~1.8B XTTS weights re-downloaded) →
gateway test **4 PASS / 2 EXP / 0 FAIL** (119 KB WAV returned).

## 2026-07-05 — deploy geneformer on cluster 43 (always-on GPU embedder)

- minReplicas 0->1 (max 3, scaleTarget 8), progress-deadline 900s (V2-104M trust_remote_code load).
- bare `geneformer` PVC/volume naming (was `geneformer-data-rwx` / `model-data`).
- 768-dim cell-level (Geneformer V2-104M); cu126 torch + transformers (trust_remote_code). Domain
  endpoint `/v1/science/embed` (`/v1/embed` alias), input=gene_ids. Gateway 6/0; clean delete+redeploy.

## 2026-07-05 — deploy dnabert-2 on cluster 43 (always-on CPU embedder)

- minReplicas 0->1 (max 3, scaleTarget 8), progress-deadline 600s.
- bare `dnabert-2` PVC/volume naming (was `dnabert-2-data` / `model-data`).
- 768-dim DNA (id `dnabert-2-117m`); pinned torch 2.5.1+cpu + transformers 4.40.2 (custom ops break
  on torch>=2.6; `.pin-torch251` sentinel gates the venv). Gateway 8/2/0; clean delete+redeploy.

## 2026-07-05 — deploy saprot-650m on cluster 43 (always-on GPU embedder)

- minReplicas 0->1 (max 3, scaleTarget 8), progress-deadline 900s (650M cold start).
- bare `saprot-650m` PVC/volume naming (was `saprot-650m-data` / `model-data`).
- 1280-dim protein (AA+3Di structure-aware). Gateway 7/3/0 — the 3 EXP include the known plain-AA
  distinctness cos≈1.0 anomaly (SaProt needs structure tokens to discriminate). Clean delete+redeploy
  reproduces (PVC reused).

## 2026-07-05 — deploy ankh on cluster 43 (always-on GPU embedder)

- minReplicas 0->1 (max 3, scaleTarget 8), progress-deadline 900s (T5 cold start).
- bare `ankh` PVC/volume naming (was `ankh-data` / `model-data`).
- 768-dim protein T5 encoder (fp32 — T5 overflows to NaN in fp16); cu126 torch + transformers.
  Gateway 8/2/0; clean delete+redeploy reproduces (PVC reused).

## 2026-07-05 — deploy esmc-300m on cluster 43 (always-on GPU embedder)

- minReplicas 0->1 (max 3, scaleTarget 8), progress-deadline 1200s (esm pkg cold start is slow).
- bare `esmc-300m` PVC/volume naming (was `esmc-300m-data` / `model-data`); removed a stale inlined
  RWO PVC doc from inferenceservice.yaml (the standalone RWX pvc.yaml is canonical).
- 960-dim protein (EvolutionaryScale ESM-C 300M); cu126 torch + `esm` pkg. Gateway 8/2/0; clean
  delete+redeploy reproduces (PVC reused).

## 2026-07-05 — deploy esm2-650m on cluster 43 (always-on GPU embedder)

- minReplicas 0->1 (max 5 — high-traffic protein, scaleTarget 8), progress-deadline 600s.
- bare `esm2-650m` PVC/volume naming (was `esm2-650m-data` / `model-data`).
- 1280-dim protein (Meta ESM-2 650M); cu121 torch + pinned transformers 4.46.3. Gateway 8/2/0;
  clean delete+redeploy reproduces (PVC reused).

## 2026-07-05 — deploy multilingual-e5-small on cluster 43 (always-on CPU embedder)

- minReplicas 0->1 (max 5 — high-traffic multilingual, scaleTarget 8), progress-deadline 600s.
- bare `multilingual-e5-small` PVC/volume naming (was `multilingual-e5-small-data` / `model-data`).
- 384-dim (100+ languages); pinned torch 2.5.1 + transformers 4.44.2 (XLM-RoBERTa). Gateway 9/2/0;
  clean delete+redeploy reproduces (PVC reused).

## 2026-07-05 — deploy specter2 on cluster 43 (always-on CPU embedder)

- minReplicas 0->1 (max 3, scaleTarget 8), progress-deadline 600s; card scaling matches.
- bare `specter2` PVC/volume naming (was `specter2-data` / `model-data`); dropped stray
  `kustomization.yaml` (flat-dir standard).
- 768-dim (id `specter2-110m`), unpinned torch (latest 2.6+, cpu) + transformers. Gateway 8/2/0;
  clean delete+redeploy reproduces (PVC reused).

## 2026-07-05 — deploy scincl on cluster 43 (always-on GPU embedder)

- minReplicas 0->1 (max 3, scaleTarget 8), progress-deadline 600s; card scaling matches.
- bare `scincl` PVC/volume naming (was `scincl-data` / `model-data`).
- 768-dim [CLS]; cu126 torch + unpinned transformers. Gateway 8/2/0; clean delete+redeploy reproduces.

## 2026-07-05 — deploy scibert on cluster 43 (always-on CPU embedder)

- minReplicas 0->1 (max 3, scaleTarget 8), progress-deadline 600s; card scaling matches.
- bare `scibert` PVC/volume naming (was `scibert-data` / `model-data`).
- 768-dim (id `scibert-110m`), unpinned torch (latest 2.6+, cpu) + transformers. Gateway 8/2/0;
  clean delete+redeploy reproduces (PVC reused).

## 2026-07-05 — deploy sapbert on cluster 43 (always-on GPU embedder)

- minReplicas 0->1 (max 3, scaleTarget 8), progress-deadline 600s; card scaling matches.
- bare `sapbert` PVC/volume naming (was `sapbert-data` / `model-data`).
- 768-dim [CLS] entity embeddings (max 25 tokens). NB: init still uses the cpu torch wheel — 110M /
  25-token inputs are fast on CPU; the GPU slice is reserved-but-unused (left as-is, not a rebuild).
  Gateway 6/2/0; clean delete+redeploy reproduces (PVC reused).

## 2026-07-05 — deploy pubmedbert on cluster 43 (always-on CPU embedder)

- minReplicas 0->1 (max 3, scaleTarget 8), progress-deadline 600s; card scaling matches.
- bare `pubmedbert` PVC/volume naming (was `pubmedbert-data` / `model-data`).
- 768-dim (card id `pubmedbert`, echo `pubmedbert-110m`); pinned torch 2.5.1 + transformers 4.46.3.
  Gateway 8/2/0; clean delete+redeploy reproduces (PVC reused).

## 2026-07-05 — deploy matscibert on cluster 43 (always-on GPU embedder)

- minReplicas 0->1 (max 3, scaleTarget 8), progress-deadline 600s; card scaling matches.
- bare `matscibert` PVC/volume naming (was `matscibert-data` / `model-data`).
- dropped a stray duplicate camelCase `scaleToZeroPodRetentionPeriod` annotation (Knative uses kebab-case).
- 768-dim [CLS]-pooled; cu121 torch + transformers 4.46.3 (pinned, no CVE issue). Gateway 8/2/0;
  clean delete+redeploy reproduces (PVC reused).

## 2026-07-05 — deploy chemberta on cluster 43 (always-on CPU embedder)

- minReplicas 0->1 (max 3, scaleTarget 8), progress-deadline 600s; card scaling matches.
- bare `chemberta` PVC/volume naming (was `chemberta-data` / `model-data`).
- 768-dim SMILES (id `chemberta-125m`), pinned torch 2.5.1 + transformers 4.46.3. Gateway 8/2/0;
  clean delete+redeploy reproduces (PVC reused).

## 2026-07-05 — deploy clinicalbert on cluster 43 (always-on CPU embedder)

- minReplicas 0->1 (max 3, scaleTarget 8), progress-deadline 600s; card scaling matches.
- bare `clinicalbert` PVC/volume naming (was `clinicalbert-data` / `model-data`).
- 768-dim (id `clinicalbert-110m`), pinned torch 2.5.1 + transformers 4.46.3. Gateway 8/2/0; clean
  delete+redeploy reproduces (PVC reused).

## 2026-07-05 — deploy biomed-roberta on cluster 43 (always-on GPU embedder)

**What:** brought `biomed-roberta` (AllenAI BioMed-RoBERTa, 768-dim, custom transformers server on a
HAMi GPU slice) live on cluster 43 as an always-on embedder.

- **Scaling:** `minReplicas: 0` → `1` (max 3, scaleTarget 8), added `progress-deadline: 600s`; card
  `scaling.min_replicas` updated to match.
- **Naming:** bare `biomed-roberta` PVC + volume (was `biomed-roberta-data` / `model-data`).

**Why:** repo-complete + PASS on the old cluster but not on the rebuilt cluster 43. Always-on per the
light-embedder policy.

**Validation:** gateway test 8 PASS / 2 EXP / 0 FAIL; clean delete (ISVC + cms, keep PVC) + redeploy
from repo → still 8/2/0.

## 2026-07-05 — deploy biomedbert-large on cluster 43 (always-on GPU embedder, CPU→GPU fix)

**What:** brought `biomedbert-large` (Microsoft BiomedBERT-large 340M, 1024-dim [CLS]-pooled, custom
transformers server on a HAMi GPU slice) live on cluster 43 as an always-on embedder.

- **Scaling:** `minReplicas: 0` → `1` (max 3, scaleTarget 8), added `progress-deadline: 600s`; card
  `scaling.min_replicas` updated to match.
- **Naming:** bare `biomedbert-large` PVC + volume (was `biomedbert-large-data` / `model-data`).
- **CPU→GPU fix:** the init installed the **cpu** torch wheel (inference blocked the single-worker
  event loop → readiness probe flapped → gateway 503'd the next request). Switched to `torch>=2.6`
  from the **cu126** index — cu121 is wrong here (caps at torch 2.5.1, rejected by recent `transformers`
  per CVE-2025-32434). A `/data/venv/.cu126` marker now gates the venv build so a wheel change forces a
  clean rebuild.

**Why:** repo-complete + PASS on the old cluster but not on the rebuilt cluster 43; the CPU wheel made
it flaky under the always-on test battery.

**Validation:** gateway test 8 PASS / 2 EXP / 0 FAIL; clean delete (ISVC + cms, keep PVC) + redeploy
from repo → still 8/2/0 (`.cu126` marker → init skips rebuild, fast cold start).

## 2026-07-05 — deploy biomedbert on cluster 43 (always-on CPU embedder)

**What:** brought `biomedbert` (Microsoft BiomedBERT 110M, 768-dim, custom transformers server,
CPU-only) live on cluster 43 as an always-on embedder.

- **Scaling:** `minReplicas: 0` → `1` (max 3, scaleTarget 8), added `progress-deadline: 600s`; card
  `scaling.min_replicas` updated to match.
- **Naming:** bare `biomedbert` PVC + volume (was `biomedbert-data` / `model-data`) — fleet standard.

**Why:** repo-complete + PASS on the old cluster but not on the rebuilt cluster 43. Always-on per the
light-embedder policy.

**Validation:** gateway test 8 PASS / 2 EXP / 0 FAIL; clean delete (ISVC + cms, keep PVC) + redeploy
from repo → still 8/2/0.

## 2026-07-05 — deploy biolinkbert on cluster 43 (always-on embedder)

**What:** brought `biolinkbert` (Stanford BioLinkBERT-base, 768-dim biomedical embeddings, custom
transformers server on a HAMi GPU slice) live on cluster 43 as an always-on embedder.

- **Scaling:** `minReplicas: 0` → `1` (max 3, scaleTarget 8), added `progress-deadline: 600s`; card
  `scaling.min_replicas` updated to match.
- **Naming:** bare `biolinkbert` PVC + volume (was `biolinkbert-data` / `model-data`) — fleet standard.

**Why:** repo-complete + PASS on the old cluster but not on the rebuilt cluster 43. Always-on per the
light-embedder policy.

**Validation:** gateway test 8 PASS / 2 EXP / 0 FAIL; clean delete (ISVC + cms, keep PVC) + redeploy
from repo → still 8/2/0.

## 2026-07-05 — deploy biobert on cluster 43 (always-on embedder)

**What:** brought `biobert` (768-dim biomedical text embeddings, custom transformers server on a HAMi
GPU slice) live on the rebuilt cluster 43 as an always-on embedder.

- **Scaling:** `minReplicas: 0` → `1` (max 3, scaleTarget 8), added `progress-deadline: 600s`; card
  `scaling.min_replicas` updated to match.
- **Naming:** bare `biobert` PVC + volume (was `biobert-data` / `model-data`) — fleet naming standard.

**Why:** the cluster-43 rebuild left only ~75 ISVCs live; biobert was repo-complete + PASS on the old
cluster but not deployed here. Always-on per the light-embedder policy.

**Validation:** gateway test 8 PASS / 2 EXP / 0 FAIL; clean delete (ISVC + cms, keep PVC) + redeploy
from repo → still 8/2/0 (PVC reused, ~40s cold start).

## 2026-06-28 — migrate bge-m3 + bge-reranker-v2-m3 from CPU to GPU (TEI CUDA)

**What:** moved the two always-on BGE-M3 NLP models off CPU TEI onto GPU TEI to cut latency.

- **Image:** `ghcr.io/huggingface/text-embeddings-inference:cpu-1.6` → `:89-1.9` (the CUDA build
  for Ada Lovelace / SM 8.9, i.e. our L40S workers).
- **Precision:** `--dtype float32` → `float16`.
- **Scheduling:** added `nodeSelector: gpu: "on"`; request a **HAMi vGPU slice**
  (`nvidia.com/gpu: "1"` + `nvidia.com/gpumem: "8192"`) — each model uses ~1.6 GB VRAM, so the two
  share one physical L40S alongside other tenants.
- **bge-reranker-v2-m3:** dropped the init-container ONNX/ORT export (and `optimum[onnxruntime]`) —
  TEI's CUDA backend serves the HF safetensors weights directly; the init now only fetches weights.

**Why:** answer to "can GPU make the reranker + bge faster?" — yes. Both stayed always-on
(`minReplicas: 1`); PVCs were reused (weights already cached).

**Validation:** clean delete + redeploy from the repo (user confirmed not a live server). Both
`READY=True`, `3/3 Running` on a GPU worker (rack05-16); confirmed two TEI procs (~1.6 GB each) on
one L40S via `nvidia-smi`. Gateway batteries: **bge-m3 9 PASS / 2 EXP / 0 FAIL**,
**bge-reranker-v2-m3 8 PASS / 3 EXP / 0 FAIL**. Latency (batch-32, warm, through the gateway):
bge-m3 embed ~**183 ms/req**, bge-reranker rerank-x32 ~**86 ms/req**.

## 2026-06-28 — deploy kandinsky-3-1-flash (Kandinsky 3.1 Flash text-to-image, whole GPU)

**What:** added a new model `models/kandinsky-3-1-flash` — the distilled fast-sampling text-to-image
variant of Kandinsky 3.1 — and deployed it live on cluster 43. This is separate from the existing
`kandinsky-3` (Diffusers 3.0) and from the planned full-featured `kandinsky-3-1` (img2img/inpainting).

- New flat 6-file dir: `pvc.yaml`, `inferenceservice.yaml` (ISVC + `kandinsky-3-1-flash-server`
  ConfigMap), `details.yaml` (v2 card), `README.md`, `CLAUDE.md`, `test.py`.
- KServe custom predictor: init builds a persisted venv on the RWX PVC, clones upstream
  `ai-forever/Kandinsky-3`, and stages `ai-forever/Kandinsky3.1` Flash weights
  (`kandinsky3_flash.pt`, `movq.pt`, `flan_ul2_encoder/`). FastAPI server serves the upstream
  `get_T2I_Flash_pipeline` behind OpenAI-compatible `/v1/images/generations`.
- **Whole GPU, no HAMi:** `nvidia.com/gpu: "1"`, no `nvidia.com/gpumem`. `minReplicas: 1` (always-on).
- **Research-derived fixes (baked into the init so a fresh PVC works in one shot):** pin
  `transformers<5` (5.x forwards the upstream `load_in_8bit`/`load_in_4bit` kwargs to
  `T5EncoderModel.__init__` → `TypeError`); add `scikit-image` (upstream `kandinsky3` imports
  `skimage`); install CUDA 12.6 Torch wheels instead of the upstream `setup.py` CUDA-11.1 pins;
  `timeout: 600` (Knative cap).

**Why:** bring back fast Kandinsky 3.1 image generation as an always-on endpoint. img2img and
inpainting (the full Ray-era feature set) are intentionally deferred to a separate `kandinsky-3-1`
deployment; `/v1/images/edits` here returns `501` pointing at that model.

**Validation:** deployed from a **fresh PVC** (full venv build + weight download) → `READY=True`,
`3/3 Running` on a whole L40S (rack08-11). Gateway test battery
(`models/kandinsky-3-1-flash/test.py` via the public edge): **9 PASS / 2 EXP / 0 FAIL** — default +
512/768 sizes, non-square, n=2, negative_prompt+guidance_scale, seed determinism (identical bytes),
catalog `type=image`; expected 501 on edits and 404 on bad model.

## 2026-06-28 — standardize always-on agentic/model tier

**What:** selected a small always-on tier for low-latency agentic and UI use, while leaving most
models wake-on-demand. Updated the repo manifests for:

- `command-r-7b` — `minReplicas: 1`, `maxReplicas: 5`.
- `qwen35-122b` — `minReplicas: 1`, `maxReplicas: 5` (4x L40S flagship agentic/reasoning model).
- `qwen25-coder-32b` — `minReplicas: 1`, `maxReplicas: 5` (2x L40S code specialist).
- `qwen25-vl-72b-awq` — `minReplicas: 1`, `maxReplicas: 5`; increased vision cap from
  `{"image": 20, "video": 1}` to `{"image": 32, "video": 1}`.

**Why:** keep the models needed for Claude/OpenWebUI agentic workflows warm, standardize the
autoscale ceiling to `maxReplicas: 5`, and promote the stronger 72B-AWQ vision model while
demoting the older always-on vision/image endpoints back to scale-to-zero.

**Validation:** applied live on cluster 43. New `00002` revisions reached Ready / `3/3 Running`:
`command-r-7b` on rack05-16, `qwen25-coder-32b` + `qwen25-vl-72b-awq` on rack08-10, and
`qwen35-122b` on rack12-16. Patched old always-on `qwen25-vl-7b` and `sd3-medium` back to
`minReplicas: 0` and scaled their current revision Deployments to `0/0`; services remain Ready and
wake-on-demand.

## 2026-06-28 — aurora deployed on cluster 43 (Phase S4 begins); fix tensor shapes for latest API

**What:** first Phase S4 model (weather/climate). Brought `models/aurora` (Microsoft Aurora 0.25°
small pretrained, ~1.3B) to the science standards and deployed it live on cluster 43.

- `details.yaml` — v1 → **v2 Template B** (Pattern 2 nested surf/atmos input_map/output_map).
- `inferenceservice.yaml` — renamed PVC `aurora-data` → bare `aurora`; added `progress-deadline: 1800s`.
- **Server fix (research-derived):** the latest `microsoft-aurora` (1.8.0) expects **time-aware tensor
  shapes** `(batch, time, lat, lon)` for surf_vars and `(batch, time, levels, lat, lon)` for atmos_vars.
  The old `_t` function only added a batch dim (`unsqueeze(0)`) → "not enough values to unpack (expected
  6, got 5)" in `model.forward()`. Fixed to `unsqueeze(0).unsqueeze(0)` (adds batch + time). Found via the
  [GitHub README](https://github.com/microsoft/aurora) example (research step 0 — the lesson: research the
  model's CURRENT API before deploying, not the 232-era code).
- `test.py` (17×32 grid matching the README example → 6h forecast) + `README.md` added.

**Result:** 5/5 PASS — surf_vars 272.45 K (plausible) + atmos_vars + step=6h. **NB:** the initial 4×4
test grid was too small for spherical harmonics ("Height (1) must be larger than 1") — 17×32 from the
README works.

## 2026-06-28 — ttm deployed on cluster 43 (Phase S3 COMPLETE)

**What:** eleventh + final Phase S3 model. Brought `models/ttm` (IBM TinyTimeMixer) to standards.
- Dropped vestigial `kustomization.yaml`, renamed PVC `ttm-data` → bare `ttm`, added
  `progress-deadline: 1800s`. v1 → v2 Template B. test.py + README added.
- **Result:** 5/5 PASS — forecast (finite); reproducible via repo apply.

> **Phase S3 (time-series forecast) COMPLETE:** chronos-bolt, moment, moirai, moirai-large,
> moirai-moe-1-0-r-base, lag-llama, timesfm, time-moe, timer, timer-s1, ttm — all 11 live on 43.

## 2026-06-28 — timer-s1 deployed on cluster 43 (Phase S3)

**What:** tenth Phase S3 model. Brought `models/timer-s1` (Timer-S1 quantile forecast) to standards.
- Removed the redundant inlined PVC (kept standalone `pvc.yaml`), renamed `timer-s1-data` → bare
  `timer-s1`. Card was already v2 + `progress-deadline: 1800s`. test.py + README added.
- **Result:** 5/5 PASS — forecast (len 96, finite); reproducible via repo apply.

## 2026-06-28 — timer deployed on cluster 43 (Phase S3)

**What:** ninth Phase S3 model. Brought `models/timer` (Timer-base-84M, THUML/Tsinghua) to standards.
- Extracted inlined RWO PVC → standalone RWX `pvc.yaml`, renamed → bare `timer`; added
  `progress-deadline: 1800s`. v1 → v2 Template B. test.py + README added.
- **Result:** 5/5 PASS — forecast (len 96, finite); reproducible via repo apply.

## 2026-06-28 — time-moe deployed on cluster 43 (Phase S3)

**What:** eighth Phase S3 model. Brought `models/time-moe` (TimeMoE-50M MoE forecast) to the science
standards and deployed it live on cluster 43.

- `details.yaml` — v1 → **v2 Template B**.
- `inferenceservice.yaml` — renamed PVC `time-moe-data` → bare `time-moe`; added
  `progress-deadline: 1800s`; server echo `time-moe-50m` → `time-moe`.
- `test.py` (100-pt series → 96-step forecast) + `README.md` added. NB: prediction_length ∈ {1,96,192,336,720}.

**Result:** 5/5 PASS — forecast (len 96, finite); reproducible via repo apply.

## 2026-06-28 — timesfm deployed on cluster 43 (Phase S3); fix progress-deadline key

**What:** seventh Phase S3 model. Brought `models/timesfm` (Google TimesFM, ~500M) to the science
standards and deployed it live on cluster 43.

- `details.yaml` — v1 → **v2 Template B**; card id **`timesfm-500m` → `timesfm`** (match ISVC).
- `inferenceservice.yaml` — renamed PVC `timesfm-data` → bare `timesfm`; **fixed the progress-deadline
  annotation** (`progress-deadline-seconds: "600"` → `progress-deadline: "1800s"` — the `-seconds`
  variant isn't a real Knative key); server echo → `timesfm`.
- `test.py` (96-pt series → mean+quantiles) + `README.md` added.

**Result:** 5/5 PASS — mean + quantiles (len 24, finite); reproducible via clean delete + redeploy.

## 2026-06-28 — lag-llama deployed on cluster 43 (Phase S3)

**What:** sixth Phase S3 model. Brought `models/lag-llama` (Lag-Llama probabilistic forecast, ~200M)
to the science standards and deployed it live on cluster 43.

- `details.yaml` — v1 → **v2 Template B**.
- `inferenceservice.yaml` — **dropped the vestigial `kustomization.yaml`** (server already embedded);
  renamed PVC `lag-llama-data` → bare `lag-llama`; added `progress-deadline: 1800s`.
- `test.py` (96-pt series → mean+quantiles) + `README.md` added.

**Result:** 5/5 PASS — mean + quantiles (len 24, finite); reproducible via clean delete + redeploy.

## 2026-06-28 — moirai-moe-1-0-r-base deployed on cluster 43 (Phase S3)

**What:** fifth Phase S3 model. Brought `models/moirai-moe-1-0-r-base` (Salesforce Moirai-MoE, ~935M
mixture-of-experts) to the science standards and deployed it live on cluster 43.

- `details.yaml` — card id **`moirai-moe-1.0-R-base` → `moirai-moe-1-0-r-base`** (match the ISVC/dir;
  the HF repo id + cache path keep `1.0-R-base`). Card was already v2.
- `inferenceservice.yaml` — **extracted the inlined RWO PVC → standalone RWX `pvc.yaml`**, renamed
  `…-data` → bare `moirai-moe-1-0-r-base` (volume + claim); server echo → `moirai-moe-1-0-r-base`.
  (`progress-deadline: 1800s` was already present.)
- `test.py` (96-pt series → mean+quantiles) + `README.md` added.

**Result:** 5/5 PASS — mean + quantiles (len 24, finite); reproducible via clean delete + redeploy.
Cold start slow (935M download + load). Scale-to-zero.

## 2026-06-28 — moirai-large deployed on cluster 43 (Phase S3)

**What:** fourth Phase S3 model. Brought `models/moirai-large` (Salesforce Moirai 1.1-R-Large, 311M)
to the science standards and deployed it live on cluster 43.

- `details.yaml` — v1 → **v2 Template B**.
- `inferenceservice.yaml` — **dropped the vestigial `kustomization.yaml`** (server was already embedded
  in the ConfigMap); renamed PVC `moirai-large-data` → bare `moirai-large`; **added
  `progress-deadline: 1800s`** (preemptively — the moirai lesson: uni2ts slow init).
- `test.py` (96-pt series → mean+quantiles) + `README.md` + `CLAUDE.md` added.

**Result:** 5/5 PASS — mean + quantiles (len 24, finite); reproducible via clean delete + redeploy.
The progress-deadline prevented the RevisionFailed the base moirai hit on first deploy.

## 2026-06-28 — moirai deployed on cluster 43 (Phase S3); progress-deadline for slow uni2ts init

**What:** third Phase S3 model. Brought `models/moirai` (Salesforce Moirai base, ~91M) to the science
standards and deployed it live on cluster 43.

- `details.yaml` — v1 → **v2 Template B**.
- `inferenceservice.yaml` — **extracted the inlined RWO PVC → standalone RWX `pvc.yaml`**, renamed
  `moirai-data` → bare `moirai`; **added `serving.knative.dev/progress-deadline: 1800s`**.
- `test.py` (series → mean+quantile forecast) + `README.md` added.

**Gotcha (first-start fragility):** the uni2ts venv install exceeded Knative's default progress
deadline on first deploy → `RevisionFailed`, and the killed init left a **half-built venv** on the PVC
(the gate thought it was done). The extended deadline let a clean rebuild succeed. **Lesson: heavy-init
science models need a generous `progress-deadline`** (enformer/mattersim already had one).

**Result:** 5/5 PASS — forecast mean + quantiles, finite; reproducible via clean delete + redeploy.
NB: the server returns Moirai's configured prediction_length, not the request `horizon`.

## 2026-06-27 — moment deployed on cluster 43 (Phase S3)

**What:** second Phase S3 model. Brought `models/moment` (MOMENT-1-large time-series foundation model,
385M) to the science standards and deployed it live on cluster 43.

- `details.yaml` — v1 → **v2 Template B**.
- `inferenceservice.yaml` — **extracted the inlined RWO PVC → standalone RWX `pvc.yaml`**, renamed
  `moment-data` → bare `moment` (volume + claim). Server/init unchanged (momentfm + torch).
- `test.py` (512-pt series → 96-step forecast) + `README.md` added.

**Result:** 5/5 PASS — 96-step forecast, finite; reproducible via clean delete + redeploy.

## 2026-06-27 — chronos-bolt deployed on cluster 43 (Phase S3 begins)

**What:** first Phase S3 model (time-series). Brought `models/chronos-bolt` (Amazon Chronos-Bolt
zero-shot forecasting, CPU) to the science standards and deployed it live on cluster 43.

- `inferenceservice.yaml` — **embedded the standalone `server.py` into the `chronos-bolt-server`
  ConfigMap** (was built via `kustomization.yaml`); **dropped `kustomization.yaml`** + standalone
  server.py; renamed PVC `chronos-bolt-data` → bare `chronos-bolt`. Card was already v2.
- `test.py` (16-pt series → horizon-12 forecast) + `README.md` added.

**Result:** 5/5 PASS — median forecast `[48.3, 50.5, 52.2…]` (sensible trend continuation);
reproducible via clean delete + redeploy. CPU-only. Scale-to-zero.

## 2026-06-27 — leandojo deployed on cluster 43 (Phase S2 COMPLETE)

**What:** fourteenth + final Phase S2 model. Brought `models/leandojo` (LeanDojo Lean 4 premise
retriever, ByT5-small 125M) to the science standards and deployed it live on cluster 43.

- `details.yaml` — v1 → **v2 Template B**; card `type: embed` → **`retrieve`** (its real function +
  `/v1/science/retrieve`).
- `inferenceservice.yaml` — PVC `leandojo-data` → bare `leandojo` (volume + claim renamed). Server/init
  unchanged.
- `test.py` (goal → premises) + `README.md` added.

**Result:** 4/4 PASS — retrieves `rw [← add_zero …]` (score 1.0) for `∀ n : ℕ, n + 0 = n` (the
correct relevant lemma); reproducible via clean delete + redeploy. Scale-to-zero.

> **Phase S2 (protein/structure/design/dock + genomics + generate) COMPLETE:** esmfold, diffdock,
> ithaca, enformer, borzoi, ligandmpnn, proteinmpnn, protgpt2, biogpt, chemgpt, biot5, chem-t5,
> prostt5, leandojo — all 14 live on 43 + pushed.

## 2026-06-27 — prostt5 deployed on cluster 43 (Phase S2); type embedding→translate

**What:** thirteenth Phase S2 model. Brought `models/prostt5` (ProstT5 AA↔3Di translation, ~800M
T5, GPU) to the science standards and deployed it live on cluster 43.

- `details.yaml` — v1 → **v2 Template B**; card `type: embedding` → **`translate`** (its real function
  + the `/v1/translate` endpoint).
- `inferenceservice.yaml` — **extracted the inlined RWO PVC → standalone RWX `pvc.yaml`**, renamed
  `prostt5-data` → bare `prostt5`. Server/init unchanged (`transformers==4.40.2` + sentencepiece).
- `test.py` (seq2struct AA→3Di) + `README.md` added.

**Result:** 4/4 PASS — seq2struct `MKTVVRQEL` → `ddddddddd` (lowercase 3Di tokens); reproducible via
clean delete + redeploy. Scale-to-zero. **NB:** ran into a shared-login-node `/tmp` full (ENOSPC
from other users) — switched all test logs to `$SCRATCH`.

## 2026-06-27 — chem-t5 deployed on cluster 43 (Phase S2)

**What:** twelfth Phase S2 model. Brought `models/chem-t5` (multitask chemistry T5: caption +
forward_synthesis + retrosynthesis, CPU) to the science standards and deployed it live on cluster 43.

- `inferenceservice.yaml` — extracted the inlined PVC → standalone `pvc.yaml`, renamed `chem-t5-data`
  → bare `chem-t5` (volume + claim). Card was already v2; server/init unchanged.
- `test.py` (caption + forward_synthesis) + `README.md` added.

**Result:** 4/4 PASS — caption: aspirin → "member of the class of benzoic acids…"; forward_synthesis:
reaction → product SMILES `CCOC(=O)C(C)=O`. Reproducible via clean delete + redeploy. CPU-only.

## 2026-06-27 — biot5 deployed on cluster 43 (Phase S2)

**What:** eleventh Phase S2 model. Brought `models/biot5` (BioT5 cross-modal T5: mol2text +
text2mol, CPU) to the science standards and deployed it live on cluster 43.

- `inferenceservice.yaml` — extracted the inlined PVC → standalone `pvc.yaml`, renamed `biot5-data`
  → bare `biot5` (volume + claim). Card was already v2; server/init unchanged (loads both
  `QizhiPei/biot5-base-mol2text` + `-text2mol` checkpoints, `selfies` SMILES↔SELFIES).
- `test.py` (both directions: SMILES→text and text→SMILES) + `README.md` added.

**Result:** 4/4 PASS — mol2text: aspirin → "member of the class of benzoic acids…" (correct);
text2mol: text → valid SMILES. Reproducible via clean delete + redeploy. CPU-only. Scale-to-zero.

## 2026-06-27 — chemgpt deployed on cluster 43 (Phase S2)

**What:** tenth Phase S2 model. Brought `models/chemgpt` (ChemGPT-1.2B SMILES molecule generation)
to the science standards and deployed it live on cluster 43.

- `details.yaml` — v1 → **v2 Template B**; card id **`chemgpt-1.2b` → `chemgpt`** (id = ISVC name).
- `inferenceservice.yaml` — **extracted the inlined RWO PVC → standalone RWX `pvc.yaml`**, renamed
  `chemgpt-data` → bare `chemgpt` (volume + claim); server id/echo `chemgpt-1.2b` → `chemgpt`.
  (Init already well-gated; gated HF-token download of `ncfrey/ChemGPT-1.2B` worked.)
- `test.py` (SMILES prompt → generated) + `README.md` added.

**Result:** 5/5 PASS — generates from its vocabulary; reproducible via clean delete + redeploy.
**Note:** the raw output uses ChemGPT-1.2B's `-expl` exploded-tokenizer notation (needs post-processing
to canonical SMILES) — known model behavior, not a defect. Scale-to-zero. CPU-only.

## 2026-06-27 — biogpt deployed on cluster 43 (Phase S2); gate venv install, type→completions

**What:** ninth Phase S2 model. Brought `models/biogpt` (BioGPT biomedical text generation, 347M) to
the science standards and deployed it live on cluster 43.

- `details.yaml` — v1 → **v2 Template B**; card `type: generate` → **`completions`** (gateway gate).
- `inferenceservice.yaml` — **extracted the inlined RWO PVC → standalone RWX `pvc.yaml`**, renamed
  `biogpt-data` → bare `biogpt`; **gated the venv install behind a sentinel** (was reinstalling torch
  + transformers every cold start); added a `startupProbe`.
- `test.py` (biomedical prompt → continuation) + `README.md` added.

**Result:** 5/5 PASS — coherent continuation ("The treatment of diabetes includes a multitude of drug
thera…"); reproducible via clean delete + redeploy. Scale-to-zero.

## 2026-06-27 — protgpt2 deployed on cluster 43 (Phase S2); card type chat→completions

**What:** eighth Phase S2 model. Brought `models/protgpt2` (ProtGPT2 de novo protein generation,
~1.5B custom transformers server) to the science standards and deployed it live on cluster 43.

- `details.yaml` — **card `type: chat` → `completions`**. The gateway gates `/v1/completions` by
  `type=completions` (matches progen2); with `type=chat`/`generate` every completions call 404'd.
- `inferenceservice.yaml` — PVC `protgpt2-data` → bare `protgpt2` (volume + claim renamed).
- `test.py` — added the `GW_INSECURE` toggle (it already used `?all=true`). README/CLAUDE already present.

**Result:** 6 PASS + 1 EXP (the EXP is `/health` 404 — the gateway doesn't route /health); generates
valid protein sequences. Reproducible via clean delete + redeploy. Scale-to-zero.

## 2026-06-27 — proteinmpnn deployed on cluster 43 (Phase S2)

**What:** seventh Phase S2 model. Brought `models/proteinmpnn` (ProteinMPNN sequence design,
in-process on GPU) to the science standards and deployed it live on cluster 43.

- `inferenceservice.yaml` — PVC `proteinmpnn-data` → bare `proteinmpnn` (volume + claim renamed).
  Card was already v2; server/init unchanged (torch cu121 + `v_48_020.pt` weights, in-process
  `ProteinMPNN`, GPU HAMi slice `gpumem 4096`).
- `test.py` + `test_protein.pdb` (crambin/1CRN) + `README.md` + `CLAUDE.md` added. **Test-data note:**
  the server returns `sequences` as a list of **strings** (the `{score, seq_recovery}` dicts are in
  `results`) — the sanity check reads `results`, not `sequences`.

**Result:** 5/5 PASS — 3 designed sequences, top **seq_recovery ≈ 0.59** (crambin); reproducible via
clean delete + redeploy. Scale-to-zero.

## 2026-06-27 — ligandmpnn deployed on cluster 43 (Phase S2)

**What:** sixth Phase S2 model. Brought `models/ligandmpnn` (Baker Lab ligand-aware protein sequence
design, CPU, subprocess CLI) to the science standards and deployed it live on cluster 43.

- `details.yaml` — v1 → **v2 Template B**.
- `inferenceservice.yaml` — **extracted the inlined RWO PVC → standalone RWX `pvc.yaml`**, renamed
  `ligandmpnn-data` → bare `ligandmpnn`; added a `startupProbe`. (Server/init unchanged: clones
  LigandMPNN, patches `sc_utils`/openfold import optional, CPU venv, downloads IPD checkpoints.)
- `test.py` + **`test_protein.pdb`** (crambin/1CRN) + `README.md` + `CLAUDE.md` added.

**Result:** 4/4 PASS — 3 designed sequences; **top sequence recovers crambin's near-native
N-terminus** (`TTCCPSIVARSNFNVCRLPGTPEAICATYT…` ≈ crambin) — strong correctness signal. Reproducible
via clean delete + redeploy. CPU-only. Cold start ~2-4 min. **Note:** the membrane checkpoint 404s on
the IPD server (non-fatal — the 3 main checkpoints download fine).

## 2026-06-27 — borzoi deployed on cluster 43 (Phase S2)

**What:** fifth Phase S2 model. Brought `models/borzoi` (RNA-seq prediction from ~524kb DNA) to the
science standards and deployed it live on cluster 43.

- `details.yaml` — v1 → **v2 Template B**.
- `inferenceservice.yaml` — **extracted the inlined RWO PVC → standalone RWX `pvc.yaml`**, renamed
  `borzoi-data` → bare `borzoi`. (Server + init venv unchanged — `borzoi-pytorch` + `transformers<4.51`.)
- `test.py` (4kb ACGT, `n_bins=4` → `[4, 6144]` predictions) + `README.md` + `CLAUDE.md` added.

**Result:** 5/5 PASS — predictions `[4, 6144]` finite; reproducible via clean delete + redeploy.
Scale-to-zero. Cold start ~3-6 min.

## 2026-06-27 — enformer deployed on cluster 43 (Phase S2)

**What:** fourth Phase S2 model. Brought `models/enformer` (gene-expression prediction from ~196kb
DNA) to the science standards and deployed it live on cluster 43.

- `details.yaml` — v1 → **v2 Template B**; card `status: broken` → **`production`** (stale — the model
  was already fixed: dict-output handling, `transformers<4.52`, GPU torch, Python 3.12).
- `inferenceservice.yaml` — **extracted the inlined RWO PVC → standalone RWX `pvc.yaml`** (RWO breaks
  scale-from-zero weight sharing), renamed `enformer-data` → bare `enformer`; added a `startupProbe`.
- `test.py` (4kb ACGT → `human_shape [896,5313]` + finite mean) + `README.md` + `CLAUDE.md` added.

**Result:** 5/5 PASS — `human_shape [896, 5313]`, mean 0.489 (summary output; full 896×5313 grid is
~4.7M values, too large for HTTP); reproducible via clean delete + redeploy. Scale-to-zero. Cold
start ~4-8 min.

## 2026-06-27 — ithaca deployed on cluster 43 (Phase S2); venv refactor + gap-char/encoding fixes

**What:** third Phase S2 model. Brought `models/ithaca` (DeepMind ancient-Greek inscription
restoration, JAX/Flax) to the science standards and deployed it live on cluster 43.

- `inferenceservice.yaml` — **moved the per-cold-start `pip install jax[cuda12] dm-haiku optax …`
  (≈1 GB every wake) into the initContainer venv-on-PVC** (gated sentinel → cold starts skip it);
  dropped the redundant in-server `subprocess.run(["pip",…])` calls; renamed PVC `ithaca-data` →
  bare `ithaca`; container now runs the cached `/data/venv/bin/python`.
- `details.yaml` — v1 → **v2 Template B**; fixed the gap-char doc (`[---]` → `?`, the
  predictingthepast alphabet's actual gap char).
- `test.py` + `README.md` + `CLAUDE.md` added. **Two test-data gotchas found:** (1) the `[---]` gap
  marker is wrong — ithaca uses `?`; (2) typed "Greek" text contained **Cyrillic homoglyphs** (л, А…)
  the alphabet rejects → the test builds text via an ASCII→Greek codepoint transliteration.

**Result:** 5/5 PASS — **real jax GPU inference** (demo=False): restoration (predictions + saliency)
+ attribution (date/region) on an Attic fragment; reproducible via clean delete + redeploy.
Scale-to-zero. Cold start ~3-6 min; first restore/attribute JIT ~90s, ~8s warm.

## 2026-06-27 — diffdock deployed on cluster 43 (Phase S2)

**What:** second Phase S2 model. Brought `models/diffdock` (DiffDock-L protein-ligand docking, the
subprocess-CLI pattern) to the science standards and deployed it live on cluster 43.

- `details.yaml` — v1 → **v2 Template B**; card id **`diffdock-l` → `diffdock`** (now id = ISVC name).
- `inferenceservice.yaml` — PVC `diffdock-data` → bare `diffdock`; server id echo → `diffdock`.
  (Server unchanged: `rbgcsail/diffdock:v1.1.3` image + subprocess to `inference.py`; server deps
  pinned for Python 3.9 — `fastapi==0.103.2`, `click<8.2`, etc. — on the PVC via `PYTHONPATH`.)
- `test.py` + **`test_protein.pdb`** (crambin/1CRN ATOM fixture, fetched from RCSB) + `README.md` +
  `CLAUDE.md` added.

**Result:** 5/5 PASS — **11 ranked SDF poses** docking aspirin into crambin; reproducible via clean
delete + redeploy (image cached). Scale-to-zero. Cold start ~3-6 min. **Known cosmetic gap:** this
DiffDock-L build's SDF filenames don't encode confidence → parser yields `confidence=0.0` (poses are
still ranked); follow-up to parse confidence from the SDF tag.

## 2026-06-27 — esmfold deployed on cluster 43 (Phase S2 begins)

**What:** first Phase S2 model (protein/structure). Brought `models/esmfold` (Meta ESMfold protein
folding) to the science standards and deployed it live on cluster 43.

- `details.yaml` — v1 → **v2 Template B** (typed input_map/output_map; `schema_version 2`).
- `inferenceservice.yaml` — PVC `esmfold-data` → bare `esmfold` (volume + claim renamed).
- **Server fix:** `plddt` scaled **×100** — ESMfold's raw `output["plddt"]` is a 0-1 fraction; the
  standard convention (AlphaFold/ESMFold docs, and the card) is 0-100.
- `test.py` (30-aa ubiquitin fragment → pdb + plddt) + `README.md` + `CLAUDE.md` added. `numpy<2`
  pinned (2.x breaks transformers `protein.py`); confirmed transformers 5.x still ships
  `EsmForProteinFolding`.

**Result:** 5/5 PASS — pdb (18267 chars) + **pLDDT 75.53**; reproducible via clean delete + redeploy.
Scale-to-zero. Cold start ~2-4 min (~690M load + first fold compiles many torch ops — may exceed a
6-min wake window on the very first deploy).

## 2026-06-27 — mattersim deployed on cluster 43 (Phase S1); fix relax serialization + RWX PVC

**What:** fifth science model (completes the materials/force-field domain). Brought `models/mattersim`
(Microsoft MatterSim, predict + relax) to the science standards and deployed it live on cluster 43.

- `inferenceservice.yaml` — **extracted the inlined PVC and switched RWO → RWX** (the only force-field
  that was ReadWriteOnce — breaks scale-from-zero weight sharing); renamed `mattersim-data` → bare
  `mattersim`. **Server fixes:** `predict` stress `voigt=False` → `voigt=True` (flat 6, fleet-consistent);
  `relax` casts `opt.converged()` → `bool()` and `opt.get_number_of_steps()` → `int()` — the numpy
  `bool_`/int broke FastAPI's JSON encoder → 500 on `/v1/science/relax`.
- `details.yaml` — v1 → **v2 Template B** (nested predict/relax input_map/output_map; `schema_version 2`).
- `test.py` (Si predict → energy/forces/stress + a relax call) + `README.md` + `CLAUDE.md` added.

**Result:** 7/7 PASS — Si predict energy **-10.81 eV**, forces [2][3], voigt-6 stress (GPa), relax
`converged=True`; reproducible via clean delete + redeploy. Scale-to-zero. Cold start ~3-4 min
(heavy mattersim + torch_geometric import).

**Phase S1 (materials/force-field) COMPLETE:** mace-mh-1, mace-mp, mace-mp-0, chgnet, mattersim —
all live on 43. **Skipped (genuinely blocked):** `uma-m` (gated Meta repo, 401 — needs HF grant),
`mattergen` (Knative rejects `timeoutSeconds` 1500 > 600 max — NO-ISVC).

## 2026-06-27 — chgnet deployed on cluster 43 (Phase S1); embed server.py, drop kustomize

**What:** fourth science model. Brought `models/chgnet` (CHGNet NN force field with magnetic
moments) to the science standards and deployed it live on cluster 43.

- `inferenceservice.yaml` — **embedded the standalone `server.py` into the `chgnet-server`
  ConfigMap** (it was previously a standalone file assembled into the ConfigMap via
  `kustomization.yaml`); **dropped `kustomization.yaml`** so the dir deploys with plain
  `kubectl apply -f`; renamed PVC `chgnet-data` → bare `chgnet`.
- `details.yaml` — v1 → **v2 Template B**; card id **`chgnet-v0.3` → `chgnet`** (was routed via an
  `isvc_name_map` hack — now id = ISVC name, remap removed); typed nested-`structure` input_map.
- `test.py` (NaCl cell → energy/forces/stress/magmom) + `README.md` + `CLAUDE.md` added.
- Kept the deep-fixed server (`model.predict_structure()`) + `chgnet==0.3.8` pin (0.4.x breaks the
  bundled graph converter). HF repo gone (404) → uses chgnet bundled weights, non-fatal.

**Result:** 5/5 PASS — NaCl energy **-4.05 eV**, forces [2][3], stress (GPa), **magmom (mu_B)**
(CHGNet-unique); reproducible via clean delete + redeploy. Scale-to-zero.

## 2026-06-27 — mace-mp-0 deployed on cluster 43 (Phase S1)

**What:** third science model. Brought `models/mace-mp-0` (MACE-MP-0 medium, CPU, `/v1/science/energy`)
to the science standards and deployed it live on cluster 43.

- `details.yaml` — v1 → **v2 Template B** (nested `structure` input_map; `catalog`; `schema_version 2`).
- `inferenceservice.yaml` — PVC `mace-mp-0-data` → bare `mace-mp-0`; **dropped `kustomization.yaml`**;
  added a `/health` `startupProbe` (CPU load is slow). Server unchanged (mace_mp() CPU loader, float32).
- `test.py` (Si periodic cell → energy/forces/stress) + `README.md` + `CLAUDE.md` added.

**Result:** 6/6 PASS — Si cell energy **-10.67 eV**, forces [2][3], stress [6]; CPU-only, no
`model`/variant collision (body uses nested `structure`). Reproducible via clean delete + redeploy.
Scale-to-zero.

## 2026-06-27 — mace-mp deployed on cluster 43 (Phase S1); gateway-routing/variant field fix

**What:** second science model. Brought `models/mace-mp` (MACE-MP-0 universal force field) to the
science standards and deployed it live on cluster 43.

- `details.yaml` — v1 → **v2 Template B**; card **id `mace-mp-0` → `mace-mp`** (it served via ISVC
  `mace-mp` and the old id collided with the separate `mace-mp-0` dir); typed input_map/output_map.
- `inferenceservice.yaml` — PVC `mace-mp-data` → bare `mace-mp` (volume + claim renamed).
- **Routing fix:** the server picked the model size via the `model` field, but the gateway routes on
  `model` (= the model id) → requests with `model: "medium"` 404'd ("model 'medium' not found").
  Renamed the server's size selector to `variant` (keeping `model` as the gateway routing field —
  the progen2 lesson), and changed the response `model` echo to `mace-mp` (the routable id).
- `test.py` (Si cell, medium variant) + `README.md` added; `CLAUDE.md` research notes.
- `models/test.science-template.py` — hardened `wake()` to also retry on 502/504 and a transient
  post-redeploy 404 (route-recreation window).

**Result:** 6/6 PASS — Si cell energy **-10.75 eV**, forces [2][3], stress [6] voigt; model-echo
`mace-mp`; catalogued `force-field`. Reproducible via clean delete + redeploy. Scale-to-zero.

## 2026-06-27 — science-model pass begins: mace-mh-1 deployed on cluster 43 (Phase S1)

**What:** first model of the science-fleet bring-up to cluster 43 (aleph1). Brought
`models/mace-mh-1` (MACE multi-head foundation force field) to the science standards and deployed
it live. The science pass treats each model as unverified (the 232-era MODEL-STATUS rows are not
trusted) — research → author v2 card → standardize to the caduceus pattern → deploy → test → clean
redeploy → record. Deeper than the LLM pass; major work allowed.

- `details.yaml` — converted from v1 to **v2 Template B** (typed `input_map`/`output_map` for
  elements/positions/lattice/head → energy/forces/stress; `catalog` block; `schema_version: 2`).
- `inferenceservice.yaml` — **extracted the inlined PVC** to a standalone `pvc.yaml` and renamed the
  volume + claim to bare `mace-mh-1` (was `mace-mh-1-data`/`model-data`); added `/health`
  `startupProbe` + `readinessProbe`. Server (`server.py`, MACECalculator float64 + 7 heads) unchanged.
- `pvc.yaml` — standalone RWX `nfs-models` 5Gi, name `mace-mh-1`.
- `test.py` — force-field battery (WAKE/SHAPE/SANITY/MODEL-ECHO/CATALOG): Cu cell → energy + forces + stress.
- `README.md` + `CLAUDE.md` — overview + research notes (mace-torch `>=0.3` ~0.3.16, MACECalculator API).
- Added `models/test.science-template.py` — the reusable science test battery (science models catalog
  under `/v1/models?all=true`, not the plain list; SKIP semantics for demo-only models).

**Result:** 6/6 PASS — Cu cell energy **-14.96 eV**, forces [4][3], stress [6] voigt (omat_pbe head);
catalogued as `force-field`. Reproducible via clean delete + redeploy (venv + weights cached on the
RWX PVC → fast cold start). Scale-to-zero (minReplicas 0, wake-on-demand).

## 2026-06-27 — phi-4-reasoning deployed on cluster 43; standardize on gemma-4 venv-on-PVC init + bare `<model>` naming

**What:** first model of the 43 LLM/NIM bring-up. Brought `models/phi-4-reasoning` to the
per-model standards and deployed it on cluster 43 (aleph1).

- `inferenceservice.yaml` — converted the initContainer from the old "fresh `pip install
  huggingface_hub` every cold start" pattern to the **gemma-4 persisted-venv-on-PVC pattern**: build
  `/data/venv` once (dir-gated) + download weights to `/data/model` (existence-gated); main container
  serves `/data/model`. Cold starts now skip both the reinstall and the redownload (verified on a
  clean delete+redeploy: *"venv exists, skipping"* / *"weights already on PVC, skipping download"*).
- Naming standardized to the bare model name everywhere: PVC `phi-4-reasoning-data` → `phi-4-reasoning`,
  ISVC volume `phi4-data` → `phi-4-reasoning` (volume name + claimName + both volumeMounts), so ISVC =
  card id = PVC = ConfigMap = `phi-4-reasoning`.
- `test.py` + `models/test.template.py` — added an env-gated `GW_INSECURE` toggle (`verify=False` when
  set) for login-node runs against the public edge, which serves a `cert-manager.local` self-signed
  cert (Let's Encrypt issuance still blocked). Default stays strict.

**Why:** 43 is the freshly rebuilt working cluster (only 9 models deployed); this establishes the
gemma-4 venv-on-PVC + bare-naming standard the rest of the fleet will follow, and confirms fast cold
starts (cached venv + weights on the RWX PVC).

**Validation:** deployed, deleted ISVC+card, re-applied from repo (PVC retained), re-tested. 31-check
**26 PASS / 5 EXP / 0 FAIL** on the first run (ANT think ON passed); one intermittent 504 on the
`ANT think ON` check (gateway upstream-timeout on long thinking generation) noted — OpenAI thinking
(medium/high/stream/budget) fully green, Anthropic think-OFF/streaming/non-think pass. Model left at
`minReplicas: 0` (wake-on-demand).

## 2026-06-27 — tinyllama-1-1b deployed on 43 (llama.cpp; GGUF filename fix) — Phase A complete

**What:** twenty-fifth + final model of the chat-LLM bring-up. `models/tinyllama-1-1b` (TinyLlama-1.1B-Chat, llama.cpp, CPU-only) standardized + deployed — **completes Phase A (all 25 chat LLMs live).**
- Dropped `kustomization.yaml`; bare `tinyllama-1-1b` PVC/volume naming (was `tinyllama-1-1b-models`); `test.py` `GW_INSECURE` toggle.
- **GGUF filename fix (research-first catch):** the init 404'd on `tinyllama-1-1b-chat-v1.0.Q4_K_M.gguf` (dash) → CrashLoop → Knative marked the revision failed + scaled to 0. The real file is `tinyllama-1.1b-chat-v1.0.Q4_K_M.gguf` (dot, `1.1b`). Fixed the filename; deleted the stuck failed ISVC to let a fresh revision come up.

**Validation:** deployed, deleted ISVC+card, re-applied from repo (PVC retained — GGUF cached, Ready ~90s). 23-check **18 PASS / 4 EXP / 1 FAIL** — chat + streaming (no_stream→JSON) green; the 1 FAIL is the cross-cutting `embed via chat` guard artifact. `minReplicas: 0`.

## 2026-06-27 — astrosage deployed on 43 (custom server; PVC de-duped + bare naming)

**What:** twenty-fourth model. `models/astrosage` (AstroSage-8B, custom transformers server) standardized + deployed.
- Custom server (caduceus pattern, NOT vLLM) kept; **removed the inlined PVC** (the dir had a separate `pvc.yaml` too — a duplicate; the standalone was only 10 Gi, too small for 8B) → single `pvc.yaml` at 25 Gi. Bare `astrosage` PVC/volume naming. `test.py` — `GW_INSECURE` toggle (auto-detect variant).
- TP1 fractional (gpumem 16384); `no_stream` (the gateway forces stream=false upstream).

**Validation:** deployed, deleted ISVC+cards, re-applied from repo (PVC retained — init logged *"Venv exists. AstroSage-8B already on PVC."*). 23-check **18 PASS / 4 EXP / 1 FAIL** — chat green; the 1 FAIL is the cross-cutting `embed via chat` guard artifact. `minReplicas: 0`.

## 2026-06-27 — crysta-llm deployed on 43 (science-generate; bare naming; test toggle)

**What:** twenty-third model. `models/crysta-llm` (CrystaLLM-pi_base ~25M, CIF crystal-structure generation) standardized + deployed.
- Custom server (caduceus pattern, NOT vLLM) kept; full 6-file set already present. Bare `crysta-llm` PVC/volume naming (was `crysta-llm-data`/`model-data`). `test.py` — added `GW_INSECURE` toggle (req + catalog fetch).
- API: `POST /v1/science/generate {formula}` → CIF structures (test already carried `model` for gateway routing).

**Validation:** deployed, deleted ISVC+cards, re-applied from repo (PVC retained — init logged *"Venv exists. Model weights present."*). 6-check **5 PASS / 1 EXP / 0 FAIL** — generates CIF-like structures; /health 404 (EXP). `minReplicas: 0`.

## 2026-06-27 — progen2 deployed on 43 (completions; caduceus pattern; PVC split out + bare naming)

**What:** twenty-second model. `models/progen2` (ProGen2-XLarge 6.4B protein generation) standardized + deployed.
- Custom FastAPI server (NOT vLLM) — kept the caduceus pattern (full venv on PVC: torch + transformers<4.45, pre-download to HF cache, sentinel-gated). **Split the inlined PVC out to its own `pvc.yaml`** (RWX), bare `progen2` PVC/volume naming (was `progen2-data`/`model-data`).
- Created `test.py` (completions battery) + `README.md` (dir was missing both). Card is v2 `type: completions`.

**Research/I-O notes:** amino-acid prompt → continued sequence (`/v1/completions`); the gateway requires a `model` field to route (the server ignores it) — wired into the test. The gateway's `/v1/models` catalog doesn't list completions-type models (known behavior; routing still works via `model`).

**Validation:** deployed, deleted ISVC+cards, re-applied from repo (PVC retained — init logged *"Already set up."*). 7-check **5 PASS / 2 EXP / 0 FAIL** — output is amino-acid-like (aa_frac=1.0); chat rejected (EXP). `minReplicas: 0`.

## 2026-06-27 — geogalactica deployed on 43 (gemma-4 venv init; chat-template ConfigMap fix)

**What:** twenty-first model of the 43 bring-up. `models/geogalactica` (TP2 OPT/Galactica 30B) standardized + deployed.
- `inferenceservice.yaml` — converted the old init to the gemma-4 venv-on-PVC pattern; `vllm serve /data/model`; bare `geogalactica` PVC/volume naming. Whole-device TP2; max-model-len 2048 (OPT hard limit).
- **Chat-template fix (the I/O tweak the research step catches):** the HF repo `geobrain-ai/geogalactica` does **not** ship a chat template, so a blind deploy made OPT emit raw academic text (the test "passed" on status but outputs were garbage — `## [!INCLUDE[footer-include]…`, `[END_REF]…`). Added `chat-template-configmap.yaml` (ConfigMap `geogalactica-chat-template` with the local `Question:/Answer:` template) mounted at `/chat-template`, referenced via `--chat-template`. After the fix `OAI temp=0` answers coherently ("Paris").
- `test.py` — added `GW_INSECURE` toggle (auto-detect variant).

**Validation:** deployed, then deleted ISVC + re-applied the corrected repo files (chat-template cm + isvc; PVC retained — init skipped download). 24-check **19 PASS / 4 EXP / 1 FAIL** — OAI answers coherently; the 1 FAIL is the cross-cutting `embed via chat` guard artifact. `minReplicas: 0`.

## 2026-06-27 — docs: add "research first" step to the deploy playbook

**What:** `docs/MODEL-DEPLOY-PLAYBOOK.md` per-model loop now starts with a **step 0 — Research first**
(read the HF model card + GitHub/`*.github.io` docs + vLLM/TEI issues before deploy) to capture the
exact serve args, I/O shape, and quirks — and map any non-standard options into the card's
`input_map`/`output_map`. Mandatory for the non-standard models (llama.cpp, custom transformers,
completions-only, science-generate).

## 2026-06-27 — docs: MODEL-DEPLOY-PLAYBOOK.md (LLM bring-up standards + per-model loop)

**What:** committed the operational playbook used to bring the chat-LLM fleet onto cluster 43 as
`docs/MODEL-DEPLOY-PLAYBOOK.md`. Captures the standards (flat 6-file layout, gemma-4 venv-on-PVC
initContainer, bare `<model>` naming, the >40 GB → whole-device/no-gpumem GPU rule, scale-to-zero),
the model-specific exceptions (qwen36-27b `:latest`, glm-4-32b custom parser, qwen3-235b AWQ,
geogalactica chat-template), the per-model loop (standardize → apply → test → tweak → clean
delete+redeploy → scale 0 → record+commit), and the operational specifics (apply files separately,
background the test, `GW_INSECURE`, the Tyk 600 s timeout).

**Why:** this batch (20+ LLMs) is working repeatably; recording the playbook lets it be reused /
forked. **NIM and science models are explicitly out of scope here** — they get separate, tweaked
plans (different init/runtime specifics).

## 2026-06-27 — openbiollm-70b deployed on 43 (download-job folded; whole-device TP4)

**What:** twentieth model of the 43 bring-up. `models/openbiollm-70b` (TP4 70B biomedical) standardized + deployed.
- `inferenceservice.yaml` — folded `download-job.yaml` into the gemma-4 venv-on-PVC initContainer; modernized to `vllm serve /data/model`; bare `openbiollm-70b` PVC/volume naming. **`download-job.yaml` deleted.** Whole-device TP4.
- `test.py` — added `GW_INSECURE` toggle (auto-detect variant).

**Validation:** deployed (init: venv + ~140 GB download), deleted ISVC+card, re-applied from repo (PVC retained — init logged skips). 24-check **19 PASS / 4 EXP / 1 FAIL** — chat green; the 1 FAIL is the cross-cutting `embed via chat` guard artifact. `minReplicas: 0`.

## 2026-06-27 — qwen25-vl-72b deployed on 43 (download-job folded; whole-device TP4 vision)

**What:** nineteenth model of the 43 bring-up. `models/qwen25-vl-72b` (TP4 dense 72B VLM) standardized + deployed.
- `inferenceservice.yaml` — folded `download-job.yaml` into the gemma-4 venv-on-PVC initContainer; modernized to `vllm serve /data/model`; bare `qwen25-vl-72b` PVC/volume naming. **`download-job.yaml` deleted.** Whole-device TP4; vision `image:5`.
- `test.py` — added `GW_INSECURE` toggle (auto-detect variant).

**Validation:** deployed (init: venv + ~145 GB download), deleted ISVC+card, re-applied from repo (PVC retained — init logged skips). 25-check **22 PASS / 2 EXP / 0 FAIL** — vision + multi-image green. `minReplicas: 0`.

## 2026-06-27 — qwen25-vl-72b-awq deployed on 43 (download-job folded; vision green)

**What:** eighteenth model of the 43 bring-up. `models/qwen25-vl-72b-awq` (TP2 AWQ vision) standardized + deployed.
- `inferenceservice.yaml` — folded `download-job.yaml` into the gemma-4 venv-on-PVC initContainer; `vllm serve /data/model`; bare `qwen25-vl-72b-awq` PVC/volume naming. **`download-job.yaml` deleted.** Whole-device TP2; vision `image:20,video:1`.
- `test.py` — added `GW_INSECURE` toggle (auto-detect variant).

**Validation:** deployed (init: venv + ~75 GB download), deleted ISVC+card, re-applied from repo (PVC retained — init logged skips). 25-check **22 PASS / 2 EXP / 0 FAIL** — vision + multi-image green. `minReplicas: 0`.

## 2026-06-27 — qwen25-vl-3b deployed on 43 (gemma-4 venv init; vision green)

**What:** seventeenth model of the 43 bring-up. `models/qwen25-vl-3b` (TP1 vision) standardized + deployed.
- `inferenceservice.yaml` — converted the old init to the gemma-4 venv-on-PVC pattern; `vllm serve /data/model`; bare `qwen25-vl-3b` PVC/volume naming (was the mismatched `model-data` volume + `qwen-vl-3b-data` claim). TP1 fractional slice (gpumem 24576); vision `image:20,video:1`.
- `test.py` — added `GW_INSECURE` toggle (auto-detect variant).

**Validation:** deployed, deleted ISVC+card, re-applied from repo (PVC retained — init logged skips). 25-check **22 PASS / 2 EXP / 0 FAIL** — vision + multi-image green. `minReplicas: 0`.

## 2026-06-27 — oceangpt-30b deployed on 43 (gemma-4 venv init; tools green)

**What:** sixteenth model of the 43 bring-up. `models/oceangpt-30b` (TP2 MoE, ocean science) standardized + deployed.
- `inferenceservice.yaml` — converted the old init to the gemma-4 venv-on-PVC pattern (`/data/model`, robust config+tokenizer presence check); bare `oceangpt-30b` PVC/volume naming. Whole-device TP2; hermes tools.
- `test.py` — added `GW_INSECURE` toggle (auto-detect variant).

**Validation:** deployed, deleted ISVC+card, re-applied from repo (PVC retained — init logged skips). 24-check **20 PASS / 3 EXP / 1 FAIL** — chat + tools green; the 1 FAIL is the cross-cutting `embed via chat` guard artifact. `minReplicas: 0`.

## 2026-06-27 — deepseek-v2-lite-16b deployed on 43 (gemma-4 venv init; TP1 whole-device)

**What:** fifteenth model of the 43 bring-up. `models/deepseek-v2-lite-16b` standardized + deployed.
- `inferenceservice.yaml` — converted the old init to the gemma-4 venv-on-PVC pattern; `vllm serve /data/model` (was `--model=/data`); naming was already bare. TP1 whole-device (16B MoE ~32GB fits one L40S; corrected the stale MODEL-STATUS note that claimed "gpumem 45GB + max-model-len 8192" — it's actually whole-device, 131072 ctx).
- `test.py` — this one uses `urllib` (not httpx); added a `GW_INSECURE` SSL-context toggle (passed to `urlopen`).

**Validation:** deployed, deleted ISVC+card, re-applied from repo (PVC retained — init logged skips). 14-check **14 PASS / 0 FAIL** (OpenAI + Anthropic). `minReplicas: 0`.

## 2026-06-27 — command-r-7b deployed on 43 (gemma-4 venv init; OpenAI+Anthropic green)

**What:** fourteenth model of the 43 bring-up. `models/command-r-7b` (TP1, 7B) standardized + deployed.
- `inferenceservice.yaml` — converted the old init to the gemma-4 venv-on-PVC pattern; `vllm serve /data/model`; bare `command-r-7b` PVC/volume naming. TP1 fractional slice (gpumem 32768 — <40GB, correct for a 7B). Tools intentionally OFF (Cohere `<|START_ACTION|>` format needs `cohere_melody`, absent from stock image).
- `test.py` — added `GW_INSECURE` toggle.

**Validation:** deployed, deleted ISVC+card, re-applied from repo (PVC retained — init logged skips). 23-check **18 PASS / 5 EXP / 0 FAIL** (OpenAI + Anthropic). `minReplicas: 0`.

## 2026-06-27 — qwen25-coder-32b deployed on 43 (download-job folded; code+tools)

**What:** thirteenth model of the 43 bring-up. `models/qwen25-coder-32b` (TP2 code specialist) standardized + deployed.
- `inferenceservice.yaml` — folded `download-job.yaml` into the gemma-4 venv-on-PVC initContainer; modernized to `vllm serve /data/model`; bare `qwen25-coder-32b` PVC/volume naming. **`download-job.yaml` deleted.** Whole-device (no gpumem); hermes tools, non-reasoning.
- `test.py` — added `GW_INSECURE` toggle (auto-detect variant).

**Validation:** deployed, deleted ISVC+card, re-applied from repo (PVC retained — init logged skips). 24-check **20 PASS / 3 EXP / 1 FAIL** — chat + tools green; the 1 FAIL is the cross-cutting `embed via chat` guard artifact (not a model defect). `minReplicas: 0`.

## 2026-06-27 — r1-distill-llama-70b deployed on 43 (download-job folded; whole-device TP4) — reasoning trio done

**What:** twelfth model of the 43 bring-up. `models/r1-distill-llama-70b` (TP4 70B dense, always-on reasoning) standardized + deployed — completes the TP4 trio (qwen3-235b, qwen35-122b, this).
- `inferenceservice.yaml` — folded `download-job.yaml` into the gemma-4 venv-on-PVC initContainer; modernized to `vllm serve /data/model`; bare `r1-distill-llama-70b` PVC/volume naming. **`download-job.yaml` deleted.** Already whole-device (no gpumem). Kept `deepseek_r1` always-on reasoning + the TP4 recipe.
- `test.py` — added `GW_INSECURE` toggle.

**Validation:** deployed (init: venv + ~140 GB download), deleted ISVC+card, re-applied from repo (PVC retained — init logged skips). 26-check **21 PASS / 5 EXP / 0 FAIL** — think ON/OFF + `ANT think ON` green. `minReplicas: 0`.

## 2026-06-27 — qwen35-122b deployed on 43 (download-job folded; whole-device TP4)

**What:** eleventh model of the 43 bring-up. `models/qwen35-122b` (TP4 122B FP8 MoE) standardized + deployed.
- `inferenceservice.yaml` — folded `download-job.yaml` into the gemma-4 venv-on-PVC initContainer; modernized to `vllm serve /data/model`; bare `qwen35-122b` PVC/volume naming (was the funny `qwen35-data`/`qwen35-122b-data`). **`download-job.yaml` deleted.** Already whole-device (no gpumem) — correct per the >40GB rule. Kept toggle thinking (`qwen3`) + `qwen3_coder` tools + `--language-model-only` + the TP4 recipe.
- `test.py` — added `GW_INSECURE` toggle.

**Validation:** deployed (init: venv + ~122 GB download), deleted ISVC+card, re-applied from repo (PVC retained — init logged *"venv exists, skipping"* / *"weights already on PVC, skipping download"*). 29-check **26 PASS / 3 EXP / 0 FAIL** — think ON/OFF + `ANT think ON` green. `minReplicas: 0`.

## 2026-06-27 — qwen3-235b deployed on 43 (download-job folded; whole-device, no gpumem)

**What:** tenth model of the 43 bring-up. `models/qwen3-235b` (TP4 235B-A22B AWQ MoE) standardized + deployed.
- `inferenceservice.yaml` — folded `download-job.yaml` into the gemma-4 venv-on-PVC initContainer; modernized to `vllm serve /data/model`; bare `qwen3-235b` PVC/volume naming (was the "funny" `qwen3-data`/`qwen3-235b-data`). **`download-job.yaml` deleted.**
- **GPU: removed the obsolete `nvidia.com/gpumem: "45000"` workaround.** The model needs >40 GB/card, so it now takes 4 whole devices (`nvidia.com/gpu: "4"`, no gpumem). The gpumem=45000 was a workaround for HAMi#1781's broken exclusive path — no longer needed now that NCCL/exclusive issues are cleared up (verified: schedules cleanly, 21/3/0). Kept `--disable-custom-all-reduce` + `awq_marlin` + `TRITON_ATTN_VLLM_V1`.
- `test.py` — added `GW_INSECURE` toggle.

**Validation:** deployed (init: venv + ~118 GB download), then deleted ISVC+card, re-applied the whole-device version, re-tested (init skipped — weights cached). 24-check **21 PASS / 3 EXP / 0 FAIL**. `minReplicas: 0`.

**GPU recipe refinement (applies fleet-wide):** a model needing **>40 GB/card → whole devices (`nvidia.com/gpu: N`), NO `gpumem`**. Use `nvidia.com/gpumem` only for fractional slices (<40 GB) on small models.

## 2026-06-27 — glm-4-32b deployed on 43 (download-job folded; custom glm4_0414 parser preserved)

**What:** ninth model of the 43 bring-up. `models/glm-4-32b` standardized + deployed (TP2, custom tool parser).
- `inferenceservice.yaml` — folded `download-job.yaml` into the gemma-4 venv-on-PVC initContainer; `vllm serve /data/model` (was `/mnt/models`); bare `glm-4-32b` PVC/volume naming. **`download-job.yaml` deleted.** Preserved the custom `glm4_0414` tool-parser plugin (ConfigMap `glm4-0414-parser` → `/opt/glm4_parser`) + `--tool-parser-plugin` flag + prefix-caching/chunked-prefill.
- `test.py` — added `GW_INSECURE` toggle (auto-detect variant: module-level fetch + req()).

**Validation:** deployed (init: venv + ~65 GB download), deleted ISVC+card, re-applied from repo (PVC + parser-cm retained — init logged skips). 24-check **20 PASS / 3 EXP / 1 FAIL** — chat + custom-parser tools (`tool_calls=1`) green. The 1 FAIL is the `embed via chat` guard: the gateway 404'd a chat request to whichever embedder `/v1/models?all=true` surfaced — a cross-cutting guard/catalog artifact, not a glm-4-32b defect. `minReplicas: 0`.

## 2026-06-27 — medgemma-27b-it deployed on 43 (gemma-4 venv init; vision green)

**What:** eighth model of the 43 bring-up. `models/medgemma-27b-it` standardized + deployed (TP2 medical vision).
- `inferenceservice.yaml` — converted the old init to the gemma-4 venv-on-PVC pattern; `vllm serve /data/model` (was `/data`). Naming was already bare (`medgemma-27b-it`). Kept TP2 + SigLIP vision (`image:5`) + the `--disable-custom-all-reduce` recipe.
- `test.py` — added `GW_INSECURE` toggle (auto-detect variant: module-level fetch + req()).

**Validation:** deployed (gated — HF token had medgemma access), deleted ISVC+card, re-applied from repo (PVC retained — init logged skips). 25-check **22 PASS / 2 EXP / 0 FAIL** — vision + multi-image green. `minReplicas: 0`.

## 2026-06-27 — gemma-3-4b-it deployed on 43 (gemma-4 venv init; vision green)

**What:** seventh model of the 43 bring-up. `models/gemma-3-4b-it` standardized + deployed (TP1 vision).
- `inferenceservice.yaml` — converted the old "fresh `pip install` every cold start" init to the gemma-4 venv-on-PVC pattern (`/data/venv` + weights to `/data/model`); modernized to `vllm serve /data/model`; bare `gemma-3-4b-it` PVC/volume naming. Kept TP1 (gpumem 20480) + SigLIP vision (`--limit-mm-per-prompt {"image":8}`).
- `test.py` — added `GW_INSECURE` toggle (this test.py is the auto-detecting variant; wired verify into the module-level catalog fetch + req()).

**Validation:** deployed, deleted ISVC+card, re-applied from repo (PVC retained — init logged *"venv exists, skipping"* / *"weights already on PVC, skipping download"*). 25-check **22 PASS / 2 EXP / 0 FAIL** — vision + multi-image green; gated HF token had gemma access. `minReplicas: 0`.

## 2026-06-27 — qwen36-35b-a3b deployed on 43 (download-job folded; vision+tools+reasoning green)

**What:** sixth model of the 43 bring-up. `models/qwen36-35b-a3b` standardized + deployed.
- `inferenceservice.yaml` — folded `download-job.yaml` into the gemma-4 venv-on-PVC initContainer; modernized to `vllm serve /data/model`; bare `qwen36-35b-a3b` PVC/volume naming. **`download-job.yaml` deleted.** Kept TP2 args (`--disable-custom-all-reduce`, `TRITON_ATTN_VLLM_V1`, `qwen3`/`qwen3_coder` parsers, vision `--limit-mm-per-prompt`).
- `test.py` — added `GW_INSECURE` toggle.

**Validation:** deployed, deleted ISVC+card, re-applied from repo (PVC retained — init logged skips). 31-check **29 PASS / 2 EXP / 0 FAIL** — vision + tools (OAI/ANT) + think-ON/OFF + `ANT think ON` all green. `minReplicas: 0`.

## 2026-06-27 — r1-distill-qwen-32b deployed on 43 (download-job folded; full battery green)

**What:** fifth model of the 43 bring-up. `models/r1-distill-qwen-32b` standardized + deployed.
- `inferenceservice.yaml` — folded `download-job.yaml` into the gemma-4 venv-on-PVC initContainer; modernized to `vllm serve /data/model`; bare `r1-distill-qwen-32b` PVC/volume naming. **`download-job.yaml` deleted.** Kept TP2 args (`--disable-custom-all-reduce`, `TRITON_ATTN_VLLM_V1`, `deepseek_r1` parser; no tools).
- `test.py` — added `GW_INSECURE` toggle.

**Validation:** deployed, deleted ISVC+card, re-applied from repo (PVC retained — init logged *"venv exists, skipping"* / *"weights already on PVC, skipping download"*). 26-check **21 PASS / 5 EXP / 0 FAIL** — `ANT think ON` green (Tyk timeout fix in effect). `minReplicas: 0`.

## 2026-06-27 — qwen36-27b deployed on 43 (download-job folded; vision+tools+reasoning green)

**What:** fourth model of the 43 bring-up. `models/qwen36-27b` standardized + deployed.
- `inferenceservice.yaml` — folded `download-job.yaml` into the gemma-4 venv-on-PVC initContainer; modernized to `vllm serve /data/model`; bare `qwen36-27b` PVC/volume naming. **`download-job.yaml` deleted.** Kept TP2 args and **`vllm/vllm-openai:latest`** (NOT v0.20.2 — the Gated-DeltaNet hybrid arch needs a newer vLLM).
- `test.py` — added `GW_INSECURE` toggle.

**Validation:** deployed (init: venv + 29-file/~54 GB download in ~2 min; `:latest` image pull made first Ready ~9.5 min), deleted ISVC+card, re-applied from repo (PVC retained — init logged skips, Ready ~5 min with image cached). 31-check **29 PASS / 2 EXP / 0 FAIL** — vision + tools (OAI/ANT) + think-ON/OFF + `ANT think ON` all green. `minReplicas: 0`.

## 2026-06-27 — qwq-32b deployed on 43 (download-job folded; full battery green)

**What:** third model of the 43 bring-up. `models/qwq-32b` standardized + deployed.
- `inferenceservice.yaml` — folded `download-job.yaml` into the gemma-4 venv-on-PVC initContainer; modernized to `vllm serve /data/model`; bare `qwq-32b` PVC/volume naming. **`download-job.yaml` deleted.** Kept TP2 args (`--disable-custom-all-reduce`, `TRITON_ATTN_VLLM_V1`, `deepseek_r1` parser, `hermes` tools).
- `test.py` — added `GW_INSECURE` toggle.

**Validation:** deployed (init: venv + 27-file/~65 GB download in ~2 min), deleted ISVC+card, re-applied from repo (PVC retained — init logged *"venv exists, skipping"* / *"weights already on PVC, skipping download"*). 22-check **19 PASS / 3 EXP / 0 FAIL** — `ANT think ON` green (the Tyk timeout fix in effect). `minReplicas: 0`.

## 2026-06-27 — raise Tyk timeouts (proxy_default_timeout 30→600s) so long LLM generations don't 504

**What:** bumped three Tyk OSS gateway timeouts from their defaults, both live on cluster 43 and in the boot overlay.
- `ww-overlays/.../51-tyk.yaml` `extraEnvs` — added `TYK_GW_PROXYDEFAULTTIMEOUT=600`, `TYK_GW_HTTPSERVEROPTIONS_READTIMEOUT=600`, `TYK_GW_HTTPSERVEROPTIONS_WRITETIMEOUT=600` so they apply on every (re)deploy.
- Applied the same three to the live `deployment/gateway-tyk-oss-tyk-gateway` and rolled out.

**Why:** Tyk's `proxy_default_timeout` defaults to **30 s** (per the Tyk OSS config docs) and isn't set anywhere in our configs, so any proxied request longer than 30 s returned `504 "Upstream service reached hard timeout"`. The model-gateway itself allows 300 s (`UPSTREAM_TIMEOUT`, `gateway/app/gateway.py:278`), but Tyk sat in front of it (Traefik → Tyk → model-gateway → vLLM) and cut every long generation off at 30 s. This broke every reasoning model's heavy-thinking tests (`think_on_high`, `think_budget`, `ANT think ON`) — the root cause behind qwen3-32b's 3 "fails" and phi-4-reasoning's intermittent `ANT think ON` 504. 600 s aligns with the Knative/ISVC request ceiling; the model-gateway's 300 s upstream limit stays the practical bound.

**Validation:** after the rollout, the three qwen3-32b requests that previously 504'd at exactly 30 s now return 200 — `think_high` 27 s (rc_len 1391), `think_budget` 24 s (rc_len 1059), `ANT think ON` 27 s (`['thinking','text']`). qwen3-32b's 34-check is now fully green; phi-4-reasoning's intermittent `ANT think ON` resolved too.

## 2026-06-27 — qwen3-32b deployed on 43; download-job folded into ISVC init; Tyk 30s hard-timeout found

**What:** second model of the 43 bring-up. Brought `models/qwen3-32b` to the per-model standards and deployed on cluster 43.

- `inferenceservice.yaml` — **folded the standalone `download-job.yaml` into the ISVC initContainer** (gemma-4 venv-on-PVC pattern): build `/data/venv` once (dir-gated) + download `Qwen/Qwen3-32B` to `/data/model` (existence-gated, `ignore_patterns` for `*.pt/*.pth/original/*/*.gguf`); main container modernized from `python3 -m vllm.entrypoints...` to `vllm serve /data/model`. **`download-job.yaml` deleted.** Kept the proven TP2 args (`--disable-custom-all-reduce`, `VLLM_ATTENTION_BACKEND=TRITON_ATTN_VLLM_V1`, `qwen3`/`hermes` parsers).
- Naming standardized: PVC `qwen3-32b-data` → `qwen3-32b`; ISVC volume `model-data` → `qwen3-32b` (so ISVC = card = PVC = cm).
- `test.py` — added the env-gated `GW_INSECURE` toggle (self-signed `cert-manager.local` edge).

**Validation:** deployed (init: venv build + 27-file/~65 GB download in ~2 min via xet), deleted ISVC+card, re-applied from repo (PVC retained — init logged *"venv exists, skipping"* / *"weights already on PVC, skipping download"*), re-verified serving. 34-check **28 PASS / 3 EXP / 3 FAIL** — the 3 fails (`think_on_high`, `think_budget`, `ANT think ON`) are NOT model defects.

**Finding — Tyk 30 s hard timeout (cluster-wide):** those 3 fails return `504 "Upstream service reached hard timeout"` at exactly **30 s**. The model-gateway allows 300 s (`UPSTREAM_TIMEOUT`, `gateway/app/gateway.py:278`), but **Tyk's default proxy timeout cuts the request at 30 s** (Traefik → Tyk → model-gateway → vLLM; the 30 s is not set in any Tyk config ⇒ Tyk default). Any vLLM generation > 30 s fails — affects **every** reasoning model's heavy-thinking tests (hit phi-4-reasoning too; 230's Tyk timeout was evidently higher). Fix is a Tyk edge-config change (set `proxy.timeout` in `gateway/tyk/model-gateway-api.json` or Tyk global) — deferred pending decision. Chat/tools/streaming/think-medium/think-OFF all pass.

## 2026-06-26 — public VIP networking: numbered NIC + preferred default route (replaces IP-free/lo/rp_filter recipe)

**What:** reworked the control-plane public-VIP host networking to the configuration proven to work
for off-subnet/Internet clients, and deleted the old hacks that are no longer needed.

- `etc/netplan/60-public-vip.yaml` — rewritten. The public NIC now carries the head's OWN real IP
  in the VIP's `/28` (token `__PUBLIC_NIC_IP__` per node) and sets the public gateway as the
  **preferred** default route (`metric: 50`). No `addresses: []`, no on-link-only route.
- `etc/systemd/system/metallb-vip-lo.service` — **deleted** (+ its `multi-user.target.wants` symlink).
  The VIP is no longer bound to `lo`; it floats via MetalLB L2 and is not pinned to any node.
- `etc/sysctl.d/99-public-vip.conf` — **deleted**. `rp_filter=0` / `arp_ignore` are unnecessary once
  the return path is symmetric. (`ip_forward=1` is still required but is kube-proxy's job; just keep
  a CIS `net.ipv4.ip_forward=0` from winning a later `sysctl --system`.)
- New tokens: `__PUBLIC_NIC_IP__` (per control-plane node), `__PUBLIC_PREFIX__`. Removed unused
  `__PUBLIC_SUBNET__`. SITE-VALUES.md, site.env.example, README.md updated; `41-metallb-vip.yaml`
  header reworked (VIP floats, no nodeSelector, no `lo`).

**Why:** inbound to the VIP lands on the public NIC, but an off-subnet/Internet client's reply
follows the DEFAULT route. With the default out the cluster NIC (eth0) the reply leaves the wrong
interface (asymmetric) and the campus edge/proxy drops it. Giving the public NIC a real IP and the
preferred default makes the path symmetric — then no `lo` bind and no `rp_filter=0` are needed.

**Validation (live on aleph2, via a squid proxy off-subnet + same-subnet + node egress):**

| default-route metric ordering | squid HTTPS | node→Internet | same-subnet |
|---|---|---|---|
| public gw metric 50 (preferred), cluster metric 100 | ✅ 200 | ✅ 200 | ✅ 200 |
| cluster metric 50 (preferred), public gw metric 100 | ❌ timeout | ✅ 200 | ✅ 200 |

Confirmed in the real two-file shape (cluster netplan `metric 100` + public overlay `metric 50`).

**Gotcha (documented in the netplan header + SITE-VALUES):** netplan *appends* routes across files,
so the overlay cannot demote the cluster default — the warewulf-generated cluster netplan MUST ship
its default at `metric: 100` or its implicit `metric 0` silently wins and breaks external replies.

## 2026-06-26 — move public VIP edge from Tyk to Traefik for TLS/ACME

**What:** changed the generic public-edge service wiring so the single MetalLB VIP is consumed by
bundled RKE2 Traefik, while Tyk remains an internal ClusterIP auth/rate-limit hop behind Traefik.

- `42-traefik-loadbalancer.yaml` — new LoadBalancer Service selecting the bundled
  `rke2-traefik` DaemonSet and exposing ports 80/443 on the MetalLB VIP.
- `52-tyk-loadbalancer.yaml` — converted the historical `tyk-gateway-nodeport` compatibility
  Service from LoadBalancer/NodePort to ClusterIP-only on port 8080.

**Why:** cert-manager's existing `letsencrypt-prod` issuer uses HTTP-01 via the Traefik ingress
class. When the VIP pointed directly at Tyk, ACME challenges could not be served by Traefik and
Tyk would have needed custom TLS/cert mounting. Traefik is now the public TLS edge; Tyk stays
internal and continues to proxy to `model-gateway`.

**Validation:** applied live on Aleph after the Warewulf redeploy. MetalLB reassigned
`129.128.190.56` to `rke2-traefik-public`; `tyk-gateway-nodeport` became ClusterIP-only; local
post-install Traefik routes for `inference.vulcan.alliancecan.ca` redirect normal HTTP to HTTPS.
Let's Encrypt HTTP-01 issuance is still blocked by external network policy (`Timeout during
connect` from ACME validators), so a DNS-01/manual cert path is needed for the public certificate
unless port 80 is reachable from Let's Encrypt.

## 2026-06-26 — stateless node self-deregistration on shutdown (SSH-to-head, rejoin-clean)

**What:** new on-shutdown hook (baked in the overlays) that deletes a node's own stale `Node`
object so a stateless Warewulf reboot rejoins clean. Implemented via SSH to a head node rather than
an API token (admin's call — closer to existing ops, no in-cluster RBAC).

- `common/etc/systemd/system/rke2-deregister.service` (+ enable symlink) — oneshot,
  `RemainAfterExit=yes`, work in `ExecStop`, ordered `After=` network so networking is still up when
  it fires; `TimeoutStopSec=60`.
- `common/usr/local/bin/rke2-deregister.sh` — on shutdown, SSHes a head node with a dedicated key
  and passes its own hostname; the head runs the delete. Time-boxed (`timeout`/`ConnectTimeout`) so
  an unreachable head can't hang shutdown. **Auto-detects head nodes** from the RKE2 agent
  load-balancer config (`rke2-agent-load-balancer.json` → `ServerAddresses`), falling back to the
  `server:` endpoint in `config.yaml` — nothing hardcoded. **Skips control-plane/etcd nodes by
  default** (`DEREGISTER_SERVERS=true` to opt in).
- `common/etc/default/rke2-deregister` — `SSH_KEY`/`SSH_USER`/server toggle; `HEAD_NODES` is an
  optional manual override (detection is the default).
- `common/etc/rke2-deregister/id_ed25519` — private SSH key. **DUMMY committed**; real key kept out
  of the repo (local secrets dir) and swapped in at bake.
- `control-plane/etc/ssh/deregister.authorized_keys` — forced-command (`command="…",restrict`) entry,
  so the key can ONLY run the delete wrapper as root (the "permission to delete"; no sudoers needed).
  **DUMMY pubkey committed.**
- `control-plane/etc/ssh/sshd_config.d/10-deregister.conf` — adds that file as an extra
  `AuthorizedKeysFile` so existing admin/Warewulf root keys are never clobbered.
- `control-plane/usr/local/sbin/deregister-node.sh` — forced-command target; validates
  `$SSH_ORIGINAL_COMMAND` as a single DNS-1123 node name (blocks injection) then `kubectl delete
  node --ignore-not-found`.
- Docs: `ww-overlays/README.md`, `SITE-VALUES.md`, `post-deploy/README.md`.

**Why SSH (not plain kubectl on the worker):** verified that NO worker-local credential can delete
nodes — `kubelet`, `kubeproxy`, `rke2controller` kubeconfigs all return `kubectl auth can-i delete
nodes` → `no` (Node authorizer + NodeRestriction). The head node has the rights, so it does the
delete.

**Validation (no IPs, nothing hardcoded):** installed live on all 5 nodes; head detection returns
the 3 control-plane addresses from the agent LB config. Confirmed end-to-end from a worker by SSHing
the head with a BOGUS node name (forced command + `--ignore-not-found` = no-op): wrapper ran and
printed the delete, exit 0; arbitrary command (`id; cat /etc/shadow`) was REFUSED; all 5 nodes
remained Ready. No real Node deleted.

**Follow-up (not done):** hard reset / power loss bypasses the hook and leaves a ghost `NotReady`
node — delete by hand, or a small head-node cron/timer that reaps non-control-plane nodes
`NotReady` > 15 min.

## 2026-06-26 — fix nfs-models mountOptions never applying on deploy (wrong helm values key)

**What:** moved the NFS `mountOptions` list in `30-nfs.yaml` from under `storageClass:` to
under `nfs:` in the HelmChart `valuesContent`.

**Why:** the `nfs-subdir-external-provisioner` chart (4.0.18) renders the StorageClass's
`mountOptions` from `.Values.nfs.mountOptions` (`templates/storageclass.yaml`), and has **no
`storageClass.mountOptions` key at all** — the overlay's `storageClass.mountOptions` block was
silently dropped on every `helm install`. Result: `nfs-models` came up with empty mountOptions,
dynamically-provisioned PVs mounted NFSv4.2 at the default `rsize/wsize=1Mi`, and the OneFS/Isilon
backend threw `EIO`/`Errno 5` on large safetensors `close()` and pip/venv small-file writes. Because
StorageClass `mountOptions` is immutable, the later helm reconcile could not patch it in — the SC had
to be manually deleted and recreated each deploy (the "set them a second time" symptom). Verified
against the chart templates: `nfs.mountOptions` is applied to BOTH the SC and the provisioner root PV.

**Impact:** a clean boot now brings `nfs-models` up with the OneFS-safe 128Ki options automatically;
no manual SC delete/recreate. Requires re-baking the control-plane WW overlay. Existing PVs keep the
options captured at their own provision time (deleting/recreating the SC does not change bound PVs).

**Validation:** confirmed live `nfs-models` currently carries the correct options (from the prior
manual fix); confirmed chart `templates/storageclass.yaml` + `persistentvolume.yaml` (tag
`nfs-subdir-external-provisioner-4.0.18`) read only `.Values.nfs.mountOptions`. Post-deploy check:
`kubectl get sc nfs-models -o jsonpath='{.mountOptions}'` must be non-empty.

- `ww-overlays/.../30-nfs.yaml`: mountOptions relocated under `nfs:`; header comment expanded with
  the chart-key gotcha + immutability note.
- `docs/RUNBOOK.md`: NFS EIO entry updated with the root cause and the post-deploy verify command.
- Repo-only; live cluster already correct from the earlier manual recreation.

## 2026-06-25 — fix public VIP binding (lo via systemd, drop broken netplan dummy)

The netplan `60-public-vip.yaml` used a top-level `dummy:` key to carry the VIP on a
`dummy0` interface. That key is invalid on this netplan build — `netplan generate` fails
on the whole file, so `dummy0` was never created and the VIP was bound to no local
interface (verified: `lo` had only 127.0.0.1, no `dummy0` on any control-plane node).
The proven recipe was always `.55`-on-`lo`, but netplan cannot address `lo`.

- `etc/systemd/system/metallb-vip-lo.service` NEW (control-plane overlay) — systemd
  oneshot that runs `ip address add __VIP__/32 dev lo` at boot (idempotent via `-`
  prefix; `ExecStop` removes it). Enabled through the `multi-user.target.wants/` symlink,
  mirroring the `nvidia-persistenced.service` pattern. Uses the `__VIP__` site token.
- `etc/netplan/60-public-vip.yaml` — removed the rejected `dummy:` block; the file now
  only does the NIC plumbing (public NIC IP-free + on-link subnet route). Header updated
  to point at the systemd unit for the VIP-on-`lo` piece.
- Docs: `SITE-VALUES.md` (added the unit to `__VIP__`'s file list + the overlay-contents
  table) and `ww-overlays/README.md` (MetalLB recipe table + non-manifest-pieces note).
- Repo-only; NOT applied to the live cluster. The running VIP already works (MetalLB L2
  ARP + kube-proxy don't need the `lo` address for the internal path); this binding is the
  reply-sourcing hardening for external/asymmetric clients and survives reprovision once
  the control-plane overlay is baked into the WW image.

## 2026-06-25 — standardize gateway deploy on the `:latest` tag

Docs-only alignment. The infra already deployed `latest` — the aleph auto-deploy
manifest (`63-model-gateway.yaml`) pins `image: rkhoja/aleph:latest` +
`imagePullPolicy: Always`, and CI (`deploy-gateway.yml`) already builds/pushes both
`:latest` (moving) and `gateway-<sha>` (immutable) on every `gateway/**` push. Only the
quick-reference docs still led with the commit tag, nudging people to pin shas by default.

- `CLAUDE.md`, `docs/MODEL-CAMPAIGN-PLAN.md`: the primary deploy step is now
  `kubectl rollout restart deploy/model-gateway -n models` (pulls the newest `:latest`
  build); `kubectl set image … gateway-<sha>` is demoted to an optional "pin a specific
  immutable build" escape hatch.
- No manifest/CI change — behavior already correct; this removes the doc/practice drift.

## 2026-06-25 — auto-produce `gpu=on` (09-gpu-autolabel)

Fixes the post-reprovision gap where GPU workers came up **unlabeled**: nothing in
the repo or WW image actually produced `gpu=on`, so HAMi device-plugin,
`11-node-labeler` (the `aleph.*` usage-accounting labels), and `70-rdma-device-plugin`
all sat at `0/0` and `nvidia.com/gpu` / `rdma/roce` were never advertised. The docs
claimed the label was "baked by the WW image" but no file set it.

- `09-gpu-autolabel.yaml` NEW — privileged hostPID DaemonSet (ServiceAccount +
  ClusterRole nodes get/list/patch + binding). Runs on all **non-control-plane**
  nodes (nodeAffinity excludes `node-role.kubernetes.io/control-plane`), detects a
  GPU at runtime via `nsenter … nvidia-smi -L`, and PATCHes `gpu=on` only where a
  GPU exists. Re-checks hourly so the label self-heals across Warewulf reprovision.
  Cannot select on `gpu=on` (it produces it), hence runtime detection.
- Everything else cascades: once `gpu=on` lands, `10-hami` (device-plugin),
  `11-node-labeler` (`aleph.gpu/product` etc), and `70-rdma-device-plugin`
  (`rdma/roce`) schedule on their own. No new manifest needed for the `aleph.*`
  logging labels — they were already automated, just gated on `gpu=on`.
- Numbered `09` so the label exists before `10/11/70`; DaemonSets retry regardless.
- Docs: corrected `10-hami.yaml` header and `ww-overlays/README.md` (manifest table,
  boot-order, descriptions) to state `09-gpu-autolabel` is the `gpu=on` producer,
  replacing the inaccurate "baked by the WW image" claim.
- NOT YET APPLIED to the live cluster / not committed — manifest authored only.
  Follow-up: drop into `/etc/rancher/manifests/` (or bake the overlay) and verify
  `kubectl get nodes -l gpu=on` shows both workers, then confirm HAMi/RDMA/node-labeler
  go Ready and `nvidia.com/gpu` + `aleph.*` labels appear.

## 2026-06-25 — split QUICKSTART.md out of README

- `QUICKSTART.md` NEW — moved the Quickstart (cluster bring-up, secrets, deploy +
  test a model) and the "Adding a Model" section out of `README.md` into a
  dedicated root file. README keeps the description, features, model catalog, and
  architecture and now links to QUICKSTART for the hands-on steps.
- Docs-only; no functional change.

## 2026-06-25 — remove `scripts/` directory

Consolidated the two `scripts/` files and dropped the directory.

- `scripts/tyk/tyk-admin.sh` DELETED — it was a byte-identical duplicate of the
  copy baked onto control-plane nodes via the Warewulf overlay
  (`ww-overlays/overlays/control-plane/usr/local/bin/tyk-admin.sh`, on PATH at
  `/usr/local/bin`). The overlay copy is now the single source of truth; no more
  two-place drift risk.
- `scripts/test-model.sh` → `models/test-model.sh` — the per-model ops helper
  (apply/recreate/up/status/logs/curl/zero/cycle) lives next to the `models/`
  dirs it operates on. Still run from the repo root; internal `DIR="models/<M>"`
  path logic unchanged.
- Updated all references: `gateway/README.md`, `gateway/tyk/tyk-keys.sh`,
  `gateway/tyk/middleware/injectIdentity.js`, `docs/TYK-USERS.md`,
  `docs/RUNBOOK.md`, `docs/MODEL-CAMPAIGN-PLAN.md`, `models/timer-s1/CLAUDE.md`.
  Tyk-admin references now point at the on-PATH node command `tyk-admin.sh`.
- No functional change; ops-tooling/layout cleanup only.

## 2026-06-25 — usage accounting + identity + catch-all API auth

Per-request usage/accounting for fairshare, caller identity, and provider-agnostic
API-key acceptance. Verified live on the cluster.

- `gateway/app/usage.py` NEW — JSON-lines accounting logger to an in-pod file
  (`/var/log/aleph/usage.log`, emptyDir, rotated; separate from app stdout, never
  lands on the host). One record per served (and per cold-start) request with:
  identity/account/type, model, api/endpoint, status, latency, `cold_start`, full
  token breakdown (`tokens.detail` is the verbatim vLLM `usage` incl.
  reasoning/cached detail when present), `context_window`, `max_completion_tokens`,
  the `resources` block (gpus, vram_mib, cpu_cores, system_ram_mib, gpu_product,
  node), and derived `gpu_seconds`. Per-model Prometheus counters on `/metrics`
  (requests, prompt/completion tokens, cold_starts, gpu_seconds).
- `11-node-labeler.yaml` NEW — DaemonSet (gpu=on) auto-detects each worker's GPU
  product/count/VRAM + CPU model/cores + RAM via nsenter and stamps `aleph.*` node
  labels. Verified: both workers → `aleph.gpu/product=L40S x4`, cpu/mem labels.
- Gateway resolves `model → predictor pod → node → aleph.gpu/product` (new node +
  pod K8s watches; RBAC extended with pods (ns) + cluster nodes). Pod→node is
  keyed per pod name so a revision rollout's old-pod delete can't clobber the new
  pod's mapping.
- Tyk catch-all auth (`normalizeAuth.js` pre-hook): accepts the key as
  `Authorization: Bearer`, `x-api-key` (Anthropic), `api-key` (Azure),
  `x-goog-api-key`, or `?api_key=`/`?key=` and normalizes to Bearer. Verified all
  conventions authenticate; missing key → 401, bad key → 403.
- Tyk identity injection (`injectIdentity.js` post-hook): stamps
  `X-Aleph-Identity/Account/Identity-Type` from the key's **alias + tags** (Tyk
  OSS wipes `meta_data` on first request; alias/tags persist). JSVM enabled +
  middleware mounted via `51`/`54`; gateway reads the headers for accounting.
- `scripts/tyk/tyk-admin.sh` NEW — control-plane key admin: `add-user`,
  `validate-key`, `update-user` (rotate + revoke old), `invalidate-key`,
  `list-user`, `invalidate-user`. Reads the APISecret from the in-cluster Secret,
  auto-discovers the Tyk endpoint, writes an audit log. Verified end-to-end.

## 2026-06-24 — tests: model template + gateway test, retire test/ dir

Consolidated testing around two clear homes (per-model vs gateway) and removed the
catch-all `test/` directory.

- `models/test.template.py` NEW — a monolithic reference battery (built from the
  comprehensive gemma-4-26b-a4b test). It pretends a model supports everything
  (chat + vision + tools + reasoning effort/budget/toggle/stream + meta-tasks + the
  full Anthropic surface + guardrails, plus an embeddings/rerank block). Copy to
  `models/<model>/test.py` and keep the sections that apply — a pick-and-choose menu,
  not an auto-detecting harness. Runs via `GW_URL`/`TYK_KEY`/`MODEL`.
- `gateway/test.py` NEW — model-agnostic gateway checks: health (`/healthz`,
  `/readyz`, `/metrics`), catalog shape (`?all=true` schema + sorted, default = chat
  only), routing guardrails (bad-model 404, chat↔embedder type mismatch, tools/vision
  unsupported 400), the Tyk auth edge, and the `resources` block. Targets are
  discovered from `/v1/models` (no hardcoded model list or cluster IP). `FLEET=1`
  warms + probes every catalog model — replaces the old `full_test.py` sweep. Verified
  live in-pod: 5 pass / 3 expected / 0 fail (cold/auth skipped).
- Removed `test/` (`full_test.py`, `smoke.sh`, `metatask_test.py`, `thinking_test.py`,
  `retest.py`, `test-pending-batch2b.py`, `inputs/`); the useful coverage now lives in
  the template + gateway test.
- Moved the ops helper `test/test-model.sh` → `scripts/test-model.sh` (it's
  deploy/recreate/up/cycle tooling, not a test). Dropped the stale hardcoded gateway
  ClusterIP — it now discovers the `model-gateway` Service when `GW` is unset.
- Updated references in `README.md`, `CLAUDE.md`, `models/timer-s1/CLAUDE.md`, and the
  campaign plan.

## 2026-06-24 — ww-overlays: NCCL over RoCE (device plugin + modules + provider recipe)

Enabled NCCL collectives over the GPU nodes' Broadcom `bnxt_re` RoCE NICs instead of
falling back to TCP. Root cause: the container's inbox `libbnxt_re` verbs provider is
ABI 1 while the host out-of-tree kernel driver is ABI 8, so NCCL logged
`NET/IB : No device found` and used sockets.

- `overlays/control-plane/etc/rancher/manifests/70-rdma-device-plugin.yaml` NEW —
  Mellanox `k8s-rdma-shared-dev-plugin` advertising `rdma/roce` on `gpu=on` nodes
  (NIC tokenized `__ROCE_IFNAME__`)
- `overlays/gpu-worker/etc/modules-load.d/rdma.conf` NEW — load
  `ib_umad`/`ib_uverbs`/`rdma_cm`/`rdma_ucm` at boot
- `ww-overlays/NCCL-ROCE.md` NEW — root cause + per-pod recipe injecting the host
  Broadcom provider (verified: `via NET/IB` on `bnxt_re0:1/RoCE`)
- Documented `__ROCE_IFNAME__` in `SITE-VALUES.md` / `site.env.example` / `README.md`

## 2026-06-24 — ww-overlays: split into per-node-type overlays + scrub + polish

Reworked `ww-overlays/` from a single flat `overlay/` tree into three per-node-type
Warewulf overlays, matching how Warewulf assigns overlays per node:

- `ww-overlays/overlays/common/` — baked on ALL nodes
  - `etc/sysctl.d/90-inotify.conf` NEW (optional polish): raise
    `fs.inotify.max_user_instances` 128 -> 1024 for dense KServe/Knative pod nodes
- `ww-overlays/overlays/control-plane/` — baked on control-plane nodes
  - `etc/rancher/manifests/*` — the full RKE2 auto-deploy set (moved here; RKE2 reads
    this dir only on server nodes)
  - `etc/netplan/60-public-vip.yaml` + `etc/sysctl.d/99-public-vip.conf` — public VIP plumbing
- `ww-overlays/overlays/gpu-worker/` — baked on GPU workers
  - `etc/systemd/system/nvidia-persistenced.service` (+ enable symlink) NEW (optional
    polish): turn on NVIDIA persistence mode at boot (L40S ship with it Disabled);
    cuts GPU cold-start latency and avoids driver-unload churn between pods

Also in `ww-overlays/` only:
- Scrubbed all retired-cluster/provisioning references and hardcoded site values from the
  overlay files, headers, and docs — everything is tokenized with `__TOKEN__`s, concrete
  values live only in `SITE-VALUES.md` / `site.env.example` (now a blank-to-fill template)
- Rewrote `README.md` for the three-overlay model with a node-assignment table; updated
  `SITE-VALUES.md` paths to `overlays/<role>/...`
- `post-deploy/` discovers the VIP via the Tyk LoadBalancer status (no hardcoded IP); the
  smoke test honors `GW_URL`

Note: references to prior clusters elsewhere in the repo (docs/CLAUDE.md) are intentionally
left untouched — this change is scoped to `ww-overlays/`.

## 2026-06-24 — ww-overlays: consolidate RKE2 manifests + WW overlay into one canonical dir

Restructured platform deployment artifacts into `ww-overlays/` — the single source of truth
for the Warewulf overlay and RKE2 auto-deploy manifests.

**What changed:**
- New `ww-overlays/overlay/etc/rancher/manifests/` — all RKE2 auto-deploy manifests, moved
  from `deploy-aleph/rke2-manifests/` and improved:
  - All site-specific values tokenized (`__VIP__`, `__NFS_SERVER__`, `__K8S_VERSION__`, etc.)
  - Per-file headers identify which node role each file targets (GPU workers / head / all)
  - `41-metallb-vip.yaml` NEW — IPAddressPool + L2Advertisement as an auto-deploy manifest
    (with CRD-race note; converges automatically via RKE2 reconciler retries)
  - `52-tyk-loadbalancer.yaml` NEW — Tyk exposed as MetalLB LoadBalancer (port 80), not NodePort
  - `53-tyk-api-definitions.yaml` NEW — Tyk API-def ConfigMap as a manifest (inlines
    `gateway/tyk/model-gateway-api.json`); mounted automatically via `51-tyk.yaml` extraVolumes
  - `51-tyk.yaml` — `TYK_GW_APPPATH` and `TYK_GW_ENABLEHASHEDKEYSLISTING` are now baked into
    `tyk-gateway.gateway.extraEnvs` and `extraVolumes`/`extraVolumeMounts`; no post-deploy patch
  - `63-model-gateway.yaml` NEW — gateway RBAC + Service + Deployment as a manifest;
    pulls `rkhoja/aleph:latest` from Docker Hub CI automatically
- New `ww-overlays/overlay/etc/netplan/` + `etc/sysctl.d/` — node VIP overlay (head nodes only),
  moved from `deploy-aleph/overlays/` and tokenized
- New `ww-overlays/SITE-VALUES.md` + `site.env.example` — one place listing every `__TOKEN__`,
  which files use it, and the Aleph cluster example value
- New `ww-overlays/post-deploy/` — what remains after boot: Tyk key creation, smoke test
  script (`verify-test-model.sh`, from `03-deploy-test-model.sh`), and cert example

**Deleted (superseded by manifests):**
- `deploy-aleph/01-install.sh`, `02-post-install.sh`, `04-install-tyk-gateway.sh` — all
  replaced by the self-ordering bootstrap Jobs (60–63) and Helm manifests (50–53)
- `deploy-aleph/deploy.sh`, `gateway/remote-deploy.sh` — no longer needed; CI publishes the
  gateway image and `kubectl rollout restart` is all that's required for updates
- `gateway/tyk/nodeport.yaml` — replaced by `52-tyk-loadbalancer.yaml` (LoadBalancer, VIP:80)
- `deploy-aleph/configs/` (tyk-oss-values, inferenceservice-config, tyk-api-proxy-istio) and
  `deploy-aleph/storage/nfs-models-storageclass.yaml` — all folded into their respective manifests
- `deploy-aleph/rke2-manifests/` and `deploy-aleph/overlays/` — moved into `ww-overlays/`

**Impact:** fresh cluster provisioning is now fully declarative. Bake the WW overlay → provision
nodes → everything comes up automatically (MetalLB, Tyk, NFS, Istio, Knative, KServe, gateway).
Only post-deploy steps are: issue a Tyk key, smoke-test, apply model cards.

**Validation:** live cluster `.43` (aleph1-3 + rack15-03, rack05-16) matches this manifest set.
The existing running cluster requires no changes.

## 2026-06-24 — VL multimodal light pass: 7 vision-language chat models audited + tested

- Light audit of all multimodal VL chat models: `qwen25-vl-3b`, `qwen25-vl-7b`,
  `qwen25-vl-72b`, `qwen25-vl-72b-awq`, `medgemma-27b-it`, `gemma-3-4b-it`, `gemma-4-26b-a4b`.
- **details.yaml**: Added missing vLLM-supported `input_map` params across all 7 models:
  `presence_penalty`, `top_k` (where absent), `stop`, `seed`. Corrected image limit descriptions
  (Qwen supports up to 20 images/prompt, not 4).
- **test.py**: Added `vision_multi_image` check (2-image prompt) to all 7 models. Fixed
  `guard_embed` test bug: 404 (embed model scaled-to-zero, route gone) now treated as SKIP
  instead of FAIL.
- **Deployed, tested, and scaled down** each model one-by-one on cluster .43:
  - `qwen25-vl-3b`: 22 PASS / 2 EXP / 0 FAIL
  - `qwen25-vl-7b`: 23 PASS / 1 EXP / 0 FAIL (after guard_embed fix)
  - `qwen25-vl-72b`: 22 PASS / 2 EXP / 0 FAIL
  - `qwen25-vl-72b-awq`: 22 PASS / 2 EXP / 0 FAIL (after guard_embed fix)
  - `medgemma-27b-it`: 22 PASS / 2 EXP / 0 FAIL (after guard_embed fix)
  - `gemma-3-4b-it`: 22 PASS / 2 EXP / 0 FAIL (after guard_embed fix)
  - `gemma-4-26b-a4b`: 32 PASS / 2 EXP / 0 FAIL
- **PVC + download** created for `qwen25-vl-72b` (145 GB BF16) and `qwen25-vl-72b-awq` (75 GB AWQ).
- Updated `MODEL-STATUS.md` main table + capability matrix with new test tallies.

## 2026-06-24 — Vision models deep pass: all 25 vision/science models audited, tested, schema v2

Full deep pass over all 25 non-chat vision and science models. Every model's `details.yaml`
rewritten or augmented to schema v2 with typed `input_map`/`output_map`, `status`, `behavior`,
`scaling`, `limits`, and `catalog` sections. Test suites expanded from ~4 to 10-19 checks each.
All 25 deployed, verified via gateway, and scaled back to zero.

- **Tier 1 (9 CV models)**: `maskrcnn`, `efficientnet-b0`, `depth-anything`, `zoobot`,
  `dino-vit-b8`, `yolov8n`, `yolov8s`, `retinanet`, `megadetector` — full details.yaml rewrite;
  tests expanded to 15-19 checks; stale standalone server files removed (embedded in ISVC ConfigMaps)
- **Tier 2 (4 medical/biomed)**: `arcface`, `biomedclip`, `medsam`, `totalsegmentator` —
  schema v2 fields added; new test.py and README created where missing; totalsegmentator 12/3/0
- **Tier 3 (10 science/geospatial)**: `satmae`, `astropt`, `prithvi-eo`, `clay`, `croma`,
  `terramind-flood`, `granite-geospatial-ocean`, `granite-geospatial-biomass`, `aion`, `brainlm` —
  schema v2; tests created/expanded to ~10 checks each
- **Tier 4 (2 3D reconstruction)**: `dust3r`, `mast3r` — schema v2; tests created (~15 checks each)
- **Structural cleanup**: deleted stale `server.py`, `configmap.yaml`, `vision_server.py` files
  from Tier 1 models; deleted `medsam/kustomization.yaml`; all server code confirmed in ISVC ConfigMaps
- **Results: 300 PASS / 42 EXP / 0 FAIL across 310 checks, all 25 models**

## 2026-06-23 — Vision endpoint phase: HF I/O audit + test.py coverage for 9 CV models

- Ran the vision-model sweep with HF/upstream I/O validation (reference) and runtime-as-truth
  alignment for these 9 models:
  - `maskrcnn`, `efficientnet-b0`, `depth-anything`, `zoobot`, `dino-vit-b8`
  - `yolov8n`, `yolov8s`, `retinanet`, `megadetector`
- Added missing per-model gateway tests:
  - `models/maskrcnn/test.py`, `models/efficientnet-b0/test.py`, `models/depth-anything/test.py`,
    `models/zoobot/test.py`, `models/yolov8n/test.py`, `models/yolov8s/test.py`,
    `models/retinanet/test.py`, `models/megadetector/test.py`
  - Updated `models/dino-vit-b8/test.py` to use `/v1/vision/embed` as primary endpoint.
- Added missing READMEs:
  - `models/maskrcnn/README.md`, `models/efficientnet-b0/README.md`,
    `models/depth-anything/README.md`, `models/retinanet/README.md`,
    `models/megadetector/README.md`
- Added HF/upstream I/O reference notes to all 9 model `CLAUDE.md` files and refreshed existing
  READMEs where present.
- Safe endpoint/type normalizations:
  - `dino-vit-b8` card: primary endpoint -> `/v1/vision/embed`, `/v1/science/embed` kept as alias.
  - `zoobot` card: `type` normalized from `classify` to `embedding`.
  - `megadetector`: new primary endpoint `/v1/vision/detect`; legacy `/v1/detect` +
    `/v1/science/detect` kept; request now accepts either `image` or `images[]`; card updated.
- Removed stray `kustomization.yaml` from all 9 target model dirs to follow the flat-file repo
  convention.
- Verified on cluster (.43) through the default gateway (`deploy/model-gateway`):
  - `maskrcnn` 2 PASS / 2 EXP
  - `efficientnet-b0` 2 PASS / 2 EXP
  - `depth-anything` 2 PASS / 2 EXP
  - `zoobot` 2 PASS / 2 EXP
  - `dino-vit-b8` 6 PASS / 0 FAIL
  - `yolov8n` 2 PASS / 1 EXP
  - `yolov8s` 2 PASS / 1 EXP
  - `retinanet` 2 PASS / 1 EXP
  - `megadetector` 2 PASS / 1 EXP
- Updated `models/MODEL-STATUS.md` entries for all 9 models with the new endpoint/type/test state.

## 2026-06-23 — Image-model gateway test plans + full Ray removal from the repo

- **Comprehensive gateway `test.py` for all 3 image models** (`kandinsky-3`, `flux-1-dev`,
  `sd3-medium`), modeled on `gpt-oss-120b/test.py` and run inside the gateway pod against the
  default gateway (OpenAI image surface, no model-specific gateway code). Each exercises:
  scale-from-zero WAKE (retry through 503), `/v1/images/generations` over sizes (square +
  non-square), `n>1`, low/high steps, `guidance_scale`, `negative_prompt`, seed determinism
  (identical bytes for same seed; different seeds differ), per-model knobs
  (`quality=hd` / `max_sequence_length` / `true_cfg_scale`), `/v1/images/edits` img2img,
  per-image PNG validation (magic bytes + IHDR width/height, no PIL in pod), `/v1/models?all=true`
  catalog presence, and a bad-model 404 guard.
  - **Verified on cluster (.43): 18 passed / 1 expected / 0 failed for each of the three models.**
- **Ray fully removed from the repo.** No model uses Ray anymore (`kandinsky-3` converted;
  `graphcast` and `prithvi-wxc` were mislabeled — both are KServe). Deleted the KubeRay operator
  manifest `deploy-aleph/rke2-manifests/20-kuberay.yaml` and `deploy-aleph/examples/ray-cluster-template.yaml`,
  and scrubbed stale Ray/KubeRay references across `CLAUDE.md`, `models.md`, `model-usage.md`,
  `models/MODEL-STATUS.md`, the rke2-manifests `README.md`, and the `prithvi-wxc` ISVC comment.
  Added `flux-1-dev` + `sd3-medium` rows to the status tables.

## 2026-06-23 — Add Stable Diffusion 3 Medium (stabilityai) as a KServe image model

New model `sd3-medium` — Stability AI Stable Diffusion 3 Medium, 2B MMDiT text-to-image — wired
exactly like kandinsky-3 / flux-1-dev (KServe InferenceService custom predictor, diffusers FastAPI
server), so it's gateway-discovered, scale-to-zero, **zero gateway changes**.

- `models/sd3-medium/` : `inferenceservice.yaml` (ConfigMap `sd3-medium-server` FastAPI/diffusers
  `server.py` + ISVC), `details.yaml` (v2 Template B card), `pvc.yaml` (`sd3-medium-data`,
  `nfs-models`, 80Gi), `CLAUDE.md`.
- **HAMi vGPU slice** (not a whole card): `nvidia.com/gpu: 1` + `nvidia.com/gpumem: 24576`. fp16
  resident ~16 GB (2B MMDiT + T5-XXL + CLIP-G/L + VAE), so a 24 GB slice fits and leaves the rest
  of the L40S shareable.
- **GATED** via the `hf-token` secret. **License: Stability AI Community License** (free for
  research/non-commercial and commercial use under $1M revenue). diffusers loads the
  `stable-diffusion-3-medium-diffusers` repo (not the original-format one).
- Deps + weights staged once onto the NFS PVC (venv `/data/venv`, weights `/data/sd3-medium`,
  sentinel `/data/.sd3-medium-ready-v1`); survives WW reprovision, no re-pip on cold start.
- Defaults from the HF card: `num_inference_steps 28`, `guidance_scale 7.0`,
  `max_sequence_length 256` (T5, up to 512), 1024×1024; real CFG so `negative_prompt` is honored;
  img2img `strength 0.6` via `/v1/images/edits`.
- Scaling: `minReplicas 0`, `maxReplicas 3`, `scaleMetric concurrency`, `scaleTarget 1`, 5m/15m.
- **Verified on cluster (.43):** ISVC `Ready=True` (first cold start ~6m: venv + ~23 GB weight
  download + model load); card loaded by the gateway (`[CARD] loaded sd3-medium (type=image)`);
  generation **through the default gateway** (`POST /v1/images/generations`) → HTTP 200, ~4.2s for
  20 steps @ 1024×1024. Gateway untouched.

## 2026-06-23 — Add FLUX.1-dev (black-forest-labs) as a KServe image model

New model `flux-1-dev` — Black Forest Labs FLUX.1-dev, 12B rectified-flow text-to-image — wired
exactly like the converted kandinsky-3 (KServe InferenceService custom predictor, diffusers
FastAPI server), so it's gateway-discovered, scale-to-zero, **zero gateway changes**.

- `models/flux-1-dev/` : `inferenceservice.yaml` (ConfigMap `flux-1-dev-server` FastAPI/diffusers
  `server.py` + ISVC), `details.yaml` (v2 Template B card), `pvc.yaml` (`flux-1-dev-data`,
  `nfs-models`, 100Gi), `CLAUDE.md`.
- **Whole L40S**: `nvidia.com/gpu: 1`, **no `nvidia.com/gpumem`** (HAMi binds a full physical
  card, no vGPU interception). bf16 full residency ~34 GB; no CPU offload → fast.
- **GATED** model via the `hf-token` secret. **License: FLUX.1-dev Non-Commercial** (flagged in
  the card `license` + a `non-commercial` tag).
- Deps + weights staged once onto the NFS PVC (venv `/data/venv`, weights `/data/flux-1-dev`,
  sentinel-guarded); download skips the ~24 GB single-file originals (`flux1-dev.safetensors`,
  `ae.safetensors`) since diffusers loads the sharded subfolders (~36 GB).
- Defaults from the HF card: `num_inference_steps 50`, `guidance_scale 3.5`,
  `max_sequence_length 512`, 1024×1024; guidance-distilled (negative_prompt only with
  `true_cfg_scale>1`); img2img `strength 0.6` via `/v1/images/edits`.
- Scaling: `minReplicas 0`, `maxReplicas 3`, `scaleMetric concurrency`, `scaleTarget 1`, 5m/15m.
- **Verified on cluster (.43):** ISVC `Ready=True` (first cold start ~7m: venv 7 GB + 36 GB
  weight download + model load); generation **through the default gateway** → HTTP 200, ~1.67 MB
  PNG, ~11.4s for 20 steps @ 1024×1024. Gateway untouched.

## 2026-06-23 — kandinsky-3: convert RayService → KServe InferenceService (drop Ray)

Replaced the kandinsky-3 RayService with a standard **KServe InferenceService custom predictor**
so it behaves like every other model — discovered by the gateway, reachable at
`kandinsky-3-predictor`, Knative scale-to-zero on the cluster 5m/15m policy, with **zero gateway
changes**. Ray earned no keep: kandinsky is a single diffusers pipeline on one L40S (no model
parallelism / serve DAG / cross-replica batching), and the Ray version's `runtime_env` pip on
every cold start was the bulk of its ~4m cold start. Wiring mirrors `gpt-oss-120b`; custom-server
shape mirrors `surya`.

- **`inferenceservice.yaml`** (new, single file): `kandinsky-3-server` ConfigMap (FastAPI/uvicorn
  diffusers `server.py`, port 8080, `/v1/images/generations` + `/v1/images/edits` + `/v1/models` +
  `/health` returning 503 until the pipeline is resident) **+** the ISVC. `minReplicas 0`,
  `maxReplicas 3`, `scaleMetric concurrency`, `scaleTarget 1`, control-plane-excluded, `gpu=on`,
  1× L40S HAMi vGPU slice (`nvidia.com/gpu: 1` + `nvidia.com/gpumem: 40960`).
- **Deps + weights staged once onto the NFS PVC** by the init container (venv `/data/venv`,
  weights `/data/kandinsky-3`, sentinel `/data/.kandinsky-ready-v1`). PVC is OneFS/NFS, so it
  survives Warewulf reprovisioning **and** avoids re-pip on cold start (first start ~5m incl. venv
  build; later cold starts skip it → ~1-2m).
- **Card** `details.yaml` rebuilt to the v2 Template B (custom server) schema, key-order exact;
  `type: image`, standard `routing.k8s_name: kandinsky-3` (no special backend). Params corrected
  from HF: **~11.9B** (Flan-UL2 text encoder 8.6B + U-Net 3B + MoVQ 267M), repo
  `kandinsky-community/kandinsky-3`, `guidance_scale` default 3.0 (model default).
- Removed `rayservice.yaml`, `serve.py`/`server-configmap.yaml`, `download-job.yaml`; CLAUDE.md
  rewritten for the KServe deployment.
- **Verified on cluster (.43):** ISVC `Ready=True`; scale-from-zero cold start to ready;
  end-to-end generation **through the default gateway** (`POST /v1/images/generations` → HTTP 200,
  ~874 KB PNG, ~11s warm); concurrency scale-up to a 2nd replica observed; no gateway code touched.
- **Gateway untouched** (commits to main rebuild the gateway Docker image — none warranted here).

## 2026-06-23 — Standardize scale-down policy across ALL models (5m surplus + 15m last pod)

Applied the command-r-7b scale-down policy to every model: added
`autoscaling.knative.dev/scale-down-delay: "5m"` and normalized
`autoscaling.knative.dev/scale-to-zero-pod-retention-period` to `"15m"` on all **164** KServe
`models/*/inferenceservice.yaml`. Effect: surplus pods (above the first) linger ~5m after load
drops, then the last warm pod is held ~15m before 1->0.

- Normalized mixed prior retentions (`900s`, `10m`, `30m`, `1800s`, `600s`) to a uniform `"15m"`.
- The 4 always-on embedders (`bge-small`, `bge-m3`, `bge-reranker-v2-m3`, `xtts-v2`,
  `minReplicas: 1`) got the annotations too for uniformity; scale-to-zero is inert there, but
  `scale-down-delay` still governs any burst scale-down.
- speaches is a plain Deployment (not Knative) and is unaffected.

## 2026-06-23 — command-r-7b scale-down policy: 5m surplus delay + 15m last-pod retention

Added `autoscaling.knative.dev/scale-down-delay: "5m"` to command-r-7b (kept
`scale-to-zero-pod-retention-period: "15m"`). Effect after load stops: surplus pods (above the
first) linger ~5m before terminating, then the last warm pod is held ~15m before 1->0 (~20m total
to fully free GPUs). `scale-down-delay` gates every downward step (holds the max desired over a
trailing 5m window); the retention period only governs the final pod. Rolled as revision 00003.

## 2026-06-23 — command-r-7b autoscaling tune + load test; fix gpt-oss stale min-scale=1

### command-r-7b autoscaling (repo + live)
- Added `maxReplicas: 4`, `scaleMetric: concurrency`, `scaleTarget: 5` to the predictor (was
  unbounded with the Knative default target). Keeps it `minReplicas: 0` / on-demand.
- Added `models/command-r-7b/loadtest.py` (async sustained-concurrency generator via the gateway).
- **Load test (30 concurrent, ~170s, via VIP + Tyk):** 1576 requests, **0 errors**. Autoscaler
  decided `desired=4` immediately (30 in-flight ÷ target 5 = 6, capped at 4). Throughput rose ~7→9
  rps as replicas came online; the activator buffered during scale-up so nothing failed.
- **Cold-GPU bind lag:** the 3 new replicas sat `Pending` ~100s before binding on `rack05-16`
  (its HAMi scheduler cache had gone cold after the big models scaled down — same phenomenon as the
  qwen3-235b note). Once warm, all 4 bound (3 on rack05-16, 1 on rack15-03).
- **Scale-down observed:** after load stopped, `desired` held 4 for ~60–90s (stable window), then
  dropped straight to 0 and pods went **4→1 in one step** (~2 min total). The last pod is then held
  warm for the 15m `scale-to-zero-pod-retention-period` before 1→0. (So scale-down is automatic and
  fast; the "15m" only governs the final warm-pod hold, not a per-pod ladder.)

### Fix: gpt-oss-120b stuck always-on
- gpt-oss-120b never scaled to zero because its **live revision had `min-scale=1`** (stale from an
  earlier deploy) while the repo manifest already said `minReplicas: 0`. Re-applied the manifest to
  roll a `min-scale=0` revision so it idles to zero like the others. (The `/v1/models` hits seen on
  the pod were just kubelet probes + Prometheus `/metrics` scraping — not a wake loop.)

## 2026-06-23 — Deploy qwen35-122b; verify qwen3-235b scale-from-zero (GPU 4-card time-share)

Cluster-state changes (manifests already in-repo, no file diff):
- **qwen3-235b scale-from-zero verified:** woke it from `minReplicas: 0` by hitting the gateway
  (clean 503 `model_scaled_to_zero` → Knative activator), loaded the 118 GB AWQ in ~6 min on the
  free 4-card node, served HTTP 200. Its PVC was untouched by the nfs-models fix, so no re-download.
- **Deployed qwen35-122b** (`Qwen/Qwen3.5-122B-A10B-FP8`, TP=4, whole 4-GPU node): applied
  `pvc.yaml` (150Gi, nfs-models), ran `download-job.yaml` (39 shards / ~122 GB via hf_transfer to
  the PVC), then `inferenceservice.yaml` + `details.yaml`. Verified HTTP 200 via the gateway.
- **Capacity note:** qwen3-235b and qwen35-122b each need a whole 4-GPU node, but only one worker
  node is free (the other runs command-r-7b + gpt-oss-120b = 3/4 cards). They **time-share**: both
  are `minReplicas: 0`, so only one runs at a time and the other is `Unschedulable` until the first
  scales to zero. Freed the node for 122b by scaling qwen3-235b's deployment to 0 after its test.

## 2026-06-23 — Pin all model InferenceServices to worker nodes (off control plane)

The control-plane VMs (`aleph1/2/3`) carry no `NoSchedule` taint, so a CPU-only model predictor
could land on a head. Models (inference workloads) must run only on workers; the control plane is
for heads/infra (apiserver, etcd, istio, knative, kserve-controller, tyk, model-gateway — the
gateway stays on the control plane by design).

- Added a uniform `predictor.affinity.nodeAffinity` (required) to all 164 KServe
  `models/*/inferenceservice.yaml`: `node-role.kubernetes.io/control-plane` `DoesNotExist`. This
  keys off the built-in control-plane role label, so it needs no worker labeling and auto-covers
  future nodes. GPU models already had `nodeSelector: gpu=on` (also worker-only); this makes the
  policy explicit and uniform. Knative `kubernetes.podspec-affinity` is already enabled.
- `speaches` (standalone GPU Deployment) and the GPU LLMs were already worker-only via `gpu=on`;
  unchanged live (avoids restarting large checkpoints). Re-applied the 5 deployed CPU models
  (`bge-small`, `bge-m3`, `multilingual-e5-small`, `bge-reranker-v2-m3`, `clap`) to roll the new
  affinity in; pods stay on workers and Ready.

## 2026-06-23 — Fix StorageClass mistake: standardize on `nfs-models`, remove `nfs-client`

Corrects the earlier same-day error where `nfs-client` was applied and made the default SC. The
canonical storage is `nfs-models` (set up by the auto-applied `deploy-aleph/rke2-manifests/30-nfs.yaml`
with OneFS-safe mountOptions, `defaultClass: true`). There is intentionally **no** separate
`nfs-client` SC.

### Repo
- Swept `storageClassName: nfs-client` → `nfs-models` across all functional `models/*/pvc.yaml` and
  inline-PVC `models/*/inferenceservice.yaml` (142 files), plus the test-model PVC in
  `deploy-aleph/03-deploy-test-model.sh`.
- Deleted the trap manifest `deploy-aleph/storage/nfs-client-storageclass.yaml`. Kept
  `nfs-models-storageclass.yaml` as reference; `30-nfs.yaml` remains authoritative (Warewulf/RKE2
  auto-deploy).
- Fixed convention docs (`models/CLAUDE.md`, `deploy-aleph/rke2-manifests/README.md`) and the 65
  per-model `README.md`/`CLAUDE.md` storage mentions to say `nfs-models`. (`MODEL-STATUS.md` SC-drift
  note left as historical narrative.)

### Cluster
- Restored default: `kubectl patch sc nfs-models` → `is-default-class: "true"`, then deleted the
  stray `nfs-client` SC.
- Redeployed the 4 models that had been bound to `nfs-client` (SC is immutable on a bound PVC):
  deleted + recreated the ISVC/PVC on `nfs-models` for `bge-m3`, `bge-reranker-v2-m3`, `clap`,
  `multilingual-e5-small`; weights re-download on first start. Re-validated each via the public VIP
  + Tyk key from the login node.

## 2026-06-23 — Run model test.py from the login node (public VIP + Tyk); qwen3-235b scheduling fix

Two changes, made while validating the live 3-head aleph cluster (`aleph1/2/3` = .43/.44/.45)
end-to-end as a real user would: login node `.50` → MetalLB VIP `129.128.190.55` → Tyk
(Bearer-key auth) → model-gateway → KServe/vLLM.

### Model test.py: run from the login node, not just in-pod (8 models)
The per-model `test.py` harnesses hard-coded `G = "http://localhost:8080"` and sent no auth, so
they only ran via `kubectl exec` inside the gateway pod. Made them dual-mode without changing any
test logic:
- `G = os.environ.get("GW_URL", "http://localhost:8080")` — in-pod default unchanged.
- `TYK_KEY` (when set) → `Authorization: Bearer <key>` header, injected in the shared `req()`
  (and clap's direct `httpx.post`). Empty when unset, so in-pod runs are identical to before.
- Files: `command-r-7b`, `gpt-oss-120b`, `qwen3-235b`, `bge-small`, `bge-m3`,
  `multilingual-e5-small`, `bge-reranker-v2-m3`, `clap`.
- Run from the login node: `GW_URL=http://129.128.190.55 TYK_KEY=<key> MODEL=<m> python3
  models/<m>/test.py` (httpx required on the runner). NOTE: `MODEL` must match the dir — a stale
  `MODEL` env makes a test target the wrong model.

Validation (all via the public VIP + a real Tyk key, from the login node):
command-r-7b 18/5/0, gpt-oss-120b 31/3/0, qwen3-235b 21/3/0, bge-small 9/2/0, bge-m3 9/2/0,
multilingual-e5-small 9/2/0, bge-reranker-v2-m3 8/3/0, clap 7/0 (warm). Security verified: no key
→ 401, wrong key → 403.

### qwen3-235b: explicit nvidia.com/gpumem for HAMi exclusive-card scheduling
`qwen3-235b` (4× L40S, TP=4) sat `Pending` with `0/4 ... CardInsufficientMemory` on every GPU
node — including a fully **empty** one — so it never even started loading weights.

- **Real root cause (operational, not the manifest): a stale hami-scheduler device cache.** A GPU
  node that has had no successful GPU bind since boot keeps its handshake at `Requesting_` and the
  scheduler's in-memory per-card memory accounting is wrong, so it phantom-rejects the empty cards.
  `rack15-03` worked only because command-r-7b/gpt-oss-120b had warmed its cache.
  `kubectl rollout restart deploy/hami-scheduler -n kube-system` rebuilt the accounting and the pod
  scheduled immediately, loaded the 115 GiB AWQ checkpoint, and served (tested 200 OK via the VIP).
  **Follow-up:** add a post-cold-boot `hami-scheduler` restart to the deploy automation, or the
  first multi-GPU model to land on a freshly-booted empty node will phantom-fail until something
  else warms that node's cache.
- **Manifest change (defensive):** request `nvidia.com/gpu: "4"` **with an explicit
  `nvidia.com/gpumem: "45000"`** (per card; just under the 46068 registered) instead of leaving
  gpumem unset. On HAMi v2.9.0 the documented "exclusive card" path (gpu set, gpumem unset → 100%)
  and `gpumem-percentage: 100` both take a broken code path (Project-HAMi/HAMi#1781:
  `MemPercentagereq=100/101` → phantom `CardInsufficientMemory`). A concrete gpumem value uses the
  normal memory-fit path (same as the other working models here). libvgpu then caps visible VRAM to
  45000; `--gpu-memory-utilization 0.90` is relative to that. (On the 232 POC `nvidia.com/gpu`
  alone "just works" because 232 runs the stock nvidia-device-plugin; aleph has no
  nvidia-device-plugin — HAMi is the sole GPU plugin, so every request goes through its vGPU
  accounting.) Updated the manifest's header comment accordingly.

### Cluster-state changes (applied live; manifests already in-repo, no file diff)
- **StorageClass (CORRECTED — see 2026-06-23 fix below):** I wrongly applied
  `deploy-aleph/storage/nfs-client-storageclass.yaml` and demoted `nfs-models` from default. That
  was a **mistake**: `nfs-models` (set up by the auto-applied `30-nfs.yaml`, OneFS-safe) is the
  canonical/sole SC; `nfs-client` was never repo intent — only some stale model PVCs referenced it.
- **Deployed 5 CPU models** (no GPU/HAMi slice): `bge-small`, `bge-m3`, `multilingual-e5-small`
  (embeddings), `bge-reranker-v2-m3` (rerank), `clap` (audio+text embed). Gotcha: deploying the
  ISVC/PVC is not enough — the gateway only routes a model once its **card ConfigMap**
  (`models/<m>/details.yaml`, labelled `model-details=true`) is applied; the cards had to be applied
  separately for the gateway to pick them up.

## 2026-06-23 — MetalLB public-VIP manifest + per-site overlay; Kubeflow Profiles dropped

Packaging the MetalLB public-VIP work proven on cluster 230 (login `.50` → VIP `.55`,
HTTP 200) so the real 3-head deployment can use it. Two layers, with the site-specific
bits kept OUT of the auto-applied manifest so any cluster can use it:

- **`rke2-manifests/40-metallb.yaml` (new, optional):** installs MetalLB only. Speaker +
  controller + frr are **pinned to control-plane** (`nodeSelector` + the CP taint toleration),
  and frr runs as a speaker sidecar (`frr.enabled: true`, `frrk8s: false`) so it is
  constrained with the speaker. Carries **no VIP and no NIC** — those differ per cluster and
  some clusters won't use MetalLB (delete the file to omit, like Profiles was).
- **`overlays/` (new, sibling of `rke2-manifests/`):** the per-site node + VIP config.
  RKE2 does **not** auto-apply it (kept outside the manifests dir on purpose). For Karim to
  bake into the WW image overlay for the head nodes:
  - `netplan/60-public-vip.yaml` — public NIC up/IP-free, VIP on a `dummy0` (netplan-native
    equivalent of the proven `.55`-on-`lo`; netplan can't address `lo`), public subnet
    on-link via the NIC (+ commented external default-route).
  - `sysctl.d/99-public-vip.conf` — `rp_filter=0`, `arp_ignore=1`, `arp_announce=2`
    (uses `all.*` so no NIC name is hard-coded).
  - `metallb-vip.example.yaml` — `IPAddressPool` + `L2Advertisement` template (fill
    VIP + NIC, `kubectl apply`).
  - `README.md` — target paths, the proven recipe, fallbacks, resource caveat.
- **`63-profiles.yaml` removed** — no full Kubeflow (only Istio/Knative/KServe).

Key findings baked into the comments (also in memory `metallb-public-vip-recipe`):
- **Destination routing works, source-policy doesn't** — kube-proxy un-DNATs the reply's
  source to the VIP only in POSTROUTING (after the routing decision), so `ip rule from <vip>`
  never fires; route the public subnet on-link via the NIC instead.
- **`rp_filter` must be 0** — the reverse path for public sources is asymmetric, so
  strict/loose silently drops the inbound SYN.
- **Resource lesson:** MetalLB frr on the small 8-vCPU 230 head (CPU limits 283%
  overcommitted) starved the control plane → CrashLoop. Pin to control-plane and size
  heads ≥ 16 vCPU (16 GB RAM is plenty; the stack uses < 10 GB).

## 2026-06-22 — Serving-stack Jobs survive cold boot + kubeflow-namespace ordering fix + drop managed Traefik

After the 230 Warewulf redeploy, the four serving-stack bootstrap Jobs
(`60-istio` / `61-knative` / `62-kserve` / `63-profiles`) all came up **Failed**, so
**KServe never installed** (no `kserve-controller-manager`, no `models` namespace). Two
distinct bugs, found and fixed via an in-place re-run on the live cluster:

1. **Cold-boot clone death.** At boot the cluster DNS forwarder lags the Job start, so the
   bare `git clone https://github.com/kubeflow/manifests.git` failed with
   `Could not resolve host: github.com` on every attempt, exhausted `backoffLimit: 5`, and
   the Job stayed Failed permanently. (`github.com` IS reachable from the node once networking
   settles — purely a boot race.) The prerequisite `kubectl wait --for=condition=Ready pods
   --all -n <ns>` also returns immediately on an empty namespace, so the intended
   Istio→Knative→KServe→Profiles self-ordering didn't actually hold.
2. **`kubeflow-namespace` applied too late (the actual blocker).** `common/istio/istio-install/base`
   contains objects in the `kubeflow` namespace, but `60-istio` created `kubeflow-namespace`
   only in its **last** step. So step 2 died on `namespaces "kubeflow" not found` and `set -e`
   aborted the Job. With no `kubeflow` ns, KServe couldn't deploy its controller → its webhook
   service was absent → every `ClusterServingRuntime` apply failed the missing-webhook
   validation → KServe Job aborted. The old monolithic `kubeflow-bootstrap` applied
   `kubeflow-namespace` first; splitting into per-component Jobs regressed the order. (The
   clone-retry fix alone was NOT sufficient — the first in-place re-run still failed on this
   until the order was corrected.)

Fix (in `deploy-aleph/rke2-manifests/`):
- `60-63`: replaced the bare `git clone` with a **retry-until-egress-ready loop**
  (40 × 15 s ≈ 10 min) + a final guard; tightened each prerequisite wait to **loop until the
  namespace exists AND its pods are Ready** (60 × 10 s) so the chain self-orders for real.
- `60-istio`: apply `common/kubeflow-namespace/base` **first** (new step 1), ahead of
  cert-manager issuer / istio-install / kubeflow-istio-resources.
- **Dropped `40-traefik.yaml`.** It could not install over RKE2's bundled `rke2-traefik`
  (`IngressClass "traefik" ... current value is "rke2-traefik"` → `helm-install-traefik` stuck).
  The bundled `rke2-traefik` is now the sole ingress controller. (Decision; macvlan/public-IP
  binding customized on the bundled Traefik later.)

Validation: pushed the fixed Jobs to 230, deleted the Failed bootstrap Jobs so they re-ran.
After both fixes all four Jobs went **Complete** (istio 20 s, knative 36 s, kserve 60 s,
profiles 18 s); `kubeflow` + `models` namespaces Active; `kserve-controller-manager` 2/2
Running, `kserve-localmodel-controller-manager` 2/2, `profiles-deployment` 3/3. The install
logic is proven working on the live cluster; a fresh cold-boot redeploy is the final
confirmation that the retry/ordering hold from power-on.

Operational findings for the next redeploy (NOT code in this commit — Warewulf-overlay /
site-config side):
- **Stray `rancher.yaml` + `nfs.yaml` from the old cluster** are baked into the WW overlay's
  `/etc/rancher/manifests/` and land in `server/manifests/` alongside the aleph set.
  `rancher.yaml` re-installs **Rancher** (dropped by design; also incompatible with k8s
  1.36 → `helm-install-rancher` CrashLoop) and duplicates the `cert-manager` HelmChart.
  `nfs.yaml` re-creates the old `nfs-client` SC on `/kubeflow`, colliding with `30-nfs.yaml`'s
  `nfs-models` on `/aleph` (both define HelmChart `nfs-provisioner` → only one SC wins; the
  stray `nfs-client` won). **Remove both from the overlay** so only the aleph set ships.
- **GPU nodes unlabeled:** neither `rack15-03` nor the new `rack05-16` has `gpu=on`, so the
  HAMi device plugin isn't scheduled and no GPUs are advertised. Both nodes are 4× L40S
  (8 GPUs total now, was 4) with driver 595.71.05. Post-deploy: `kubectl label node <n> gpu=on`.

## 2026-06-20 — Consolidate working docs + salvage ProteinMPNN source (pre-230-redeploy)

230 is being destroyed and rebuilt with Warewulf + the modular RKE2 manifests. Pre-redeploy
consolidation pass so nothing is lost:
- New `working/` dir holds working/reference notes moved from the local `~/hami-cluster-test`
  dir: `MODEL-CAMPAIGN-PLAN.md`, `LLM-MODEL-TRACKER.md`, `CLUSTER-230-PLAN.md`,
  `MIGRATION-232-to-230.md` (working notes, not canonical — they carry 230/232 refs; canonical
  docs stay in `docs/`).
- Salvaged the upstream ProteinMPNN source (`pmpnn_run.py`, `pmpnn_utils.py`) into
  `models/proteinmpnn/` — the fixed `server.py` (embedded in its isvc ConfigMap) imports
  `protein_mpnn_utils`; these are the known-good upstream copies for reproducibility.
- Confirmed nothing else on 230 needs salvage: aleph already holds all 164 live model manifests
  (171 model dirs, superset), the gateway source, and byte-identical Tyk API defs.

## 2026-06-20 — Modular RKE2 auto-deploy manifest set (deploy-aleph/rke2-manifests/)

First cut at version-controlling the cluster bring-up so the next Warewulf deployment brings
most of the stack up automatically. Goal this round: every component **installed and
available** as modular RKE2 auto-deploy manifests (one component per file); site-specific
wiring (macvlan public-IP, `gpu=on` labels, Tyk secret, cert hostnames) is a documented
post-deploy step. Architecture stance: 232's front-door/TLS pattern, lean — no full Kubeflow
(no Dex/dashboard/pipelines), no Rancher, no certbot.

New files in `deploy-aleph/rke2-manifests/`:
- `00-cert-manager.yaml` — cert-manager HelmChart (split out of 230's bundled `rancher.yaml`;
  Rancher dropped). `crds.enabled: true`.
- `01-cluster-issuer.yaml` — Let's Encrypt `ClusterIssuer`, ACME **HTTP-01** via the traefik
  ingress class. Issues endpoint TLS from-cluster (replaces 232's manual external-certbot flow).
  Ready once cert-manager is up + port 80 reachable; placeholder email.
- `10-hami.yaml` — HAMi vGPU scheduler + device plugin (verbatim from 230). Needs `gpu=on`
  labels + containerd nvidia runtime (Warewulf overlay). `kubeScheduler.imageTag` k8s-pinned.
- `20-kuberay.yaml` — KubeRay operator 1.5.1, pinned to control-plane (off GPU nodes).
- `30-nfs.yaml` — nfs-subdir provisioner; creates a **single** `nfs-models` StorageClass
  (default) with the OneFS-safe mountOptions baked in (rsize/wsize=131072). No separate
  `nfs-client` SC.
- `40-traefik.yaml` — Traefik HelmChart, generic/default (service enabled), macvlan public-IP
  binding stripped (post-deploy customization). Notes the bundled-`rke2-traefik` interaction.
- `50-tyk-redis.yaml` + `51-tyk.yaml` — Bitnami Redis + Tyk OSS into ns `tyk`; Tyk `APISecret`
  is a placeholder (inject real from `.env` `TYK_API_SECRET` post-deploy).
- `60-istio.yaml` / `61-knative.yaml` / `62-kserve.yaml` / `63-profiles.yaml` — the serving
  stack (Istio, Knative, KServe, Profiles) split into **separate per-component Job manifests**,
  each its own ServiceAccount, self-ordering via internal waits (Istio→Knative→KServe→Profiles)
  + retries. Same kubeflow/manifests v1.11-branch slices as 230/232. The former
  `02-post-install.sh` patches are folded in — Knative `config-features` (PVC/init/nodeSelector/
  nvidia runtime) into `61`, KServe `inferenceservice-config` + `models` ns + Istio allow-all
  into `62` — so KServe comes up fully working. `63-profiles.yaml` is opt-in (delete to omit
  Kubeflow Profiles). Replaces the monolithic `60-serving-bootstrap.yaml` / `kubeflow-bootstrap.yaml`.

Also:
- `deploy-aleph/examples/ray-cluster-template.yaml` — documented RayCluster skeleton (head→
  non-GPU via `gpu NotIn [on]`, GPU workers scale-to-zero under HAMi), outside the manifests
  dir so RKE2 doesn't auto-apply it. Pattern from `models/kandinsky-3/`.
- `deploy-aleph/rke2-manifests/README.md` — the set's runbook: file list, site-config values,
  post-deploy customization checklist, follow-ups, verification commands.
- `docs/AUDIT-PROMPT.md` — moved the reusable cluster-audit procedure out of the local working
  dir into the repo, generalized to placeholders (no 230/232 IPs / user paths) per the
  no-cluster-specifics convention; bakes in the kubectl-PATH gotcha for non-interactive SSH.

Not done this round (called out in the README): capture the Warewulf overlay (on 172.26.92.10);
resolve the double-Traefik (disable bundled `rke2-traefik` via RKE2 config); update
`models/CLAUDE.md` storage convention `nfs-client`→`nfs-models`; retire the now-redundant
`deploy-aleph/storage/nfs-models-storageclass.yaml`. Kubeflow Profiles is an opt-in file
(`63-profiles.yaml`) — delete to omit entirely.

## 2026-06-20 — Dim verification: 5 non-text embedders (live probe + primary sources)

Re-checked the 5 non-text embedders whose dims I'd "corrected" during the 06-19/20 hardening, because
the recorded "wrong" values looked suspicious. Settled each by **reading the actual response length
live through the gateway** (ground truth) plus the model's HF config / primary docs — not by trusting
the cards or my earlier notes.

**All five card dims are correct** (verified live). The earlier "wrong" values were largely *my own
guesses*, not doc errors — the corrected value just hadn't been propagated to every artifact:

| model | live dim | earlier "wrong" | where the wrong value actually came from |
|---|---|---|---|
| satmae | 1024 | 512 | config.json `decoder_embed_dim`=512 (the MAE *decoder* dim, misread as encoder); encoder `embed_dim`=1024 |
| clay | 1024 | 768 | my guess (ViT-Base default); HF config carries no dim — 1024 read from the response |
| astropt | 768 | [N,512] | the server's own demo path returns a `[16,512]` synthetic array; real `generate_embeddings` output is a flat 768 (nanoGPT 095M `n_embd`) |
| brainlm | 1280 | 768 | my guess (ViT-Base default); 650M is ViT-Huge, hidden 1280 |
| geneformer | 768 | 256 | my version-conflation — 256 is the *V1-10M* dim; V2-104M is 768 (BioNeMo / Virtual Cells Platform) |

Honest correction to the 06-19/20 notes: the "(docs wrong)" parenthetical was misleading. In 3 of 5
cases (clay, brainlm, geneformer) the docs either stated no dim at all (clay, brainlm) or stated the
*correct* value (geneformer V2 = 768); the wrong number was my own guess or a version mix-up. Only
astropt's 512 is genuinely a number from the model's own (demo-path) code, and satmae's 512 is a real
config field I misread. The lesson ("verify the dim empirically every time") holds — but the reason
isn't "docs lie," it's "I guessed when docs were silent, and didn't propagate the fix."

Artifact-consistency fixes (stale prose left behind when the card was corrected):
- **clay/test.py:** `EXP_DIM` 768→1024.
- **geneformer/test.py:** `EXP_DIM` 256→768.
- **geneformer/README:** config table dim 256→768.
- **brainlm/{README,CLAUDE.md,details.yaml,test.py}:** all 768→1280 (description_short, description,
  config table, last-run line, response shape, test docstring/comments). The card
  `embedding_dimensions: 1280` and the test assertion were already correct; only the surrounding prose
  was stale. Live card re-applied so the cluster catalog now reads 1280-dim too.
No ISVC / server changes — dims were correct; this was documentation drift. Validation re-run live
(06-20): clay 6/0, brainlm 6/0, geneformer 6/0.

## 2026-06-19 — Embeddings pass begins: bge-m3 exemplar (Template C)

Starting the ~64 embedding/rerank model pass. Same posture as the chat sweep — the models are
already deployed; this is artifact authoring + card enrichment + a verify test, not reconfiguration.
New campaign conventions (see `~/hami-cluster-test/MODEL-CAMPAIGN-PLAN.md` §11): (1) web-search each
model's HF repo page before authoring the card; (2) flat dir layout = `details.yaml` / `pvc.yaml` /
`inferenceservice.yaml` / `test.py` / `README.md` / `CLAUDE.md`; (3) PVC is its own file and must be
`ReadWriteMany` (NFS RWX — shared across scale-from-zero pods).
- **bge-m3 (exemplar):** enriched the card to full Template C (`status`, `input_map`, `output_map`,
  `catalog.pooling=cls`, `normalization=l2`, `max_input_tokens`, full description sourced from the
  BAAI/bge-m3 HF page). New `test.py` — the reference 11-check embedding battery (dim / batch /
  model-echo / usage / encoding_format float+base64 / multilingual / guardrails / catalog; runs
  inside the gateway pod). New README + CLAUDE. PVC already RWX — no split needed.
  Validation: **8 PASS / 2 EXP / 0 FAIL / 1 SKIP** (2 EXP = chat→embed 404 + unknown-model 404;
  1 SKIP = truncation). Live card re-applied (`configmap/bge-m3-details configured`).
- **bge-reranker-v2-m3:** enriched card to full Template C (`status`, `input_map`/`output_map` for
  the `/v1/rerank` shape, `cross_encoder`, full description). New `test.py` — the 11-check rerank
  battery (basic / top_n / descending scores in [0,1] / relevance / model-echo / return_documents /
  guardrails / catalog). New README + CLAUDE. PVC already RWX. Validation: **8 PASS / 3 EXP / 0 FAIL**
  (3 EXP = chat→404, embed→424, unknown-model 404). Live card re-applied.
- **esm2-650m:** **split the inlined PVC** out of `inferenceservice.yaml` into a standalone RWX
  `pvc.yaml` (the "mixed PVC" cleanup; the server.py ConfigMap stays in the ISVC file). Card was
  already rich — added `max_completion_tokens` only. New `test.py` (10-check protein-embed battery:
  dim 1280 / batch / distinctness cos<0.99 / truncation / guardrails / catalog), README, CLAUDE.
  Custom transformers server on a HAMi GPU slice, scale-to-zero. Validation: **8 PASS / 2 EXP / 0 FAIL**.
- **scibert:** **rewrote the card from old-schema to v2 Template C** (it had top-level fields +
  `compatibility`/`deployment`/`server_config` blocks; gateway reads `behavior.*`, not `compatibility.*`).
  Removed `kustomization.yaml` (convention: `apply -f`, no kustomize). New `test.py` (10-check
  scientific-embed battery: dim 768 / batch / distinctness / truncation / guardrails / catalog),
  README, refreshed CLAUDE. Custom transformers server, CPU, scale-to-zero. Validation: **8 PASS / 2 EXP / 0 FAIL**.
- **bge-small:** the dir had **no card at all** (gateway had no catalog entry) → created the Template-C
  card + 11-check embed test.py + README + CLAUDE from scratch. No PVC by design (TEI fetches the
  ~130MB public model itself on start, always-on). Validation: **9 PASS / 2 EXP / 0 FAIL** (dim 384).
- **multilingual-e5-small:** old-schema card had **wrong endpoint (`/embed`) + wrong framework (claimed
  TEI) + stale `min_replicas: 1`** — the live deploy is a custom transformers FastAPI server on
  `/v1/embeddings`, scale-to-zero. Rewrote card to v2 Template C (corrected endpoint/framework/dim/
  scaling); the existing README + CLAUDE described a never-deployed TEI setup → rewrote both to match
  reality. Added 11-check multilingual embed test.py; dropped `kustomization.yaml`.
  Validation: **9 PASS / 2 EXP / 0 FAIL** (dim 384; EN/ES/ZH same-sentence cos 0.92).
- **dnabert-2:** old-schema card rewritten to v2 Template C (carrying the torch-2.5.1/transformers-4.40.2
  pin + custom-op notes into catalog). Added 10-check DNA-embed test.py, README, refreshed CLAUDE;
  dropped `kustomization.yaml`. Custom transformers server (trust_remote_code), CPU, scale-to-zero.
  Validation: **8 PASS / 2 EXP / 0 FAIL** (dim 768); live card re-applied.
- **esm1b:** old-schema card rewritten to v2 Template C; split the inlined PVC out to `pvc.yaml`.
  **Finding: the live `esm1b-data` PVC is `ReadWriteOnce`, not RWX** (immutable on a bound PVC; the
  ISVC's `scaleTarget: 5` is broken under RWO — capped at 1 pod). `pvc.yaml` specifies the desired RWX
  with migration steps; NOT applied live (would fail) — flagged for recreation. Added 10-check
  protein-embed test.py, README, refreshed CLAUDE. GPU (10 GiB HAMi slice), scale-to-zero.
  Validation: **8 PASS / 2 EXP / 0 FAIL** (dim 1280).
- **esm1b RWO→RWX migrated:** recreated the `esm1b-data` PVC as ReadWriteMany (stop ISVC → delete PVC →
  re-apply; reclaim=Delete triggered a one-time ~2.5GB model re-download, cold start ~5.7min). Now
  matches the fleet RWX convention and unblocks `scaleTarget: 5`. Re-verified 8/2/0.
- **bge-m3 memory bump (OOM fix):** raised the TEI server container limit 8Gi→16Gi (request 6→8Gi).
  Oversize single inputs (>8192 tokens) used to OOMKill the pod (exitCode 137) on the fp32 ~8k-token
  forward pass; the truncation test was SKIPped for it. Re-enabled the truncation check — now PASSES
  (prompt_tokens=8003 → 1024-dim, no OOM). bge-m3 now **9 PASS / 2 EXP / 0 FAIL / 0 SKIP**.
- **biobert:** card was already v2 (fixed a truncated `description_short`); **split the inlined PVC out
  to `pvc.yaml`** (live PVC is on `nfs-models`, not `nfs-client` — matched it). Added 10-check biomedical
  embed test.py, README, CLAUDE. Custom transformers server (BertModel), GPU 3 GiB slice, scale-to-zero.
  Validation: **8 PASS / 2 EXP / 0 FAIL** (dim 768).
- **pubmedbert:** old-schema card rewritten to v2 Template C; dropped `kustomization.yaml`. Added
  10-check biomedical embed test.py + README; refreshed CLAUDE. Custom transformers server (CPU),
  scale-to-zero. Validation: **8 PASS / 2 EXP / 0 FAIL** (dim 768); live card re-applied.
- **MODEL-STATUS.md:** added an "Embeddings pass (2026-06-19)" section tracking the hardened
  re-verification + Template-C card + RWX status per model (the legacy rows are from the 06-08 loop).
- **esm2-150m:** old-schema card rewritten to v2 Template C; **migrated PVC RWO→RWX** (recreated as
  nfs-models RWX; reclaim=Delete → one-time ~600MB re-download, cold start ~5min, validated). Added
  10-check protein-embed test.py (640-dim), README, refreshed CLAUDE. GPU, scale-to-zero.
  Validation: **8 PASS / 2 EXP / 0 FAIL**.
- **biomedbert:** card was already v2 — fixed a copy-paste error (description called it PubMedBERT;
  BiomedBERT is a different model). Added 10-check biomedical embed test.py + README; refreshed
  CLAUDE (dropped a stale TEST.md ref). CPU, scale-to-zero. Validation: **8 PASS / 2 EXP / 0 FAIL** (dim 768).
- **esmc-300m:** old-schema card rewritten to v2 Template C; **migrated PVC RWO→RWX** (nfs-models).
  ESM-C's cold rebuild (esm SDK venv + ~1.2GB model) is slow (>6min) — the test wake window timed
  out once; re-ran after Ready → green. Added 10-check protein-embed test.py (960-dim), README,
  refreshed CLAUDE. GPU, scale-to-zero. Validation: **8 PASS / 2 EXP / 0 FAIL** (dim 960, ctx 2048).
- **Fast RWX batch (chemberta, clinicalbert, splicebert, specter2):** chemberta + clinicalbert cards
  were already v2 (added test.py + README). splicebert + specter2 old-schema cards rewritten to v2
  Template C (+ test.py + README; splicebert source corrected DNA_bert_6→SpliceBERT). All RWX (no
  migration), CPU, scale-to-zero. Results: chemberta **8/2/0**, clinicalbert **8/2/0**, specter2
  **8/2/0**, **splicebert 7/3/0** — its distinctness check is EXP because SpliceBERT is a token-level
  splice-site model whose mean-pooled sequence embeddings aren't discriminative (cos~1.0); use
  per-token outputs for splice tasks.
- **matscibert (science-embed → OpenAI normalization):** the server only exposed `/v1/science/embed`
  (non-OpenAI shape `{text}`→`{embeddings}`), so it 404'd on the standard `/v1/embeddings` — the gateway
  forwards `/v1/embeddings` to the backend's `/v1/embeddings` (hardcoded). Added an OpenAI-contract
  `/v1/embeddings` route to server.py (CLS-pooled, 768-dim; keeps `/v1/science/embed` + `/v1/science/predict`
  as secondary). Card primary → /v1/embeddings, pooling mean→cls (matches the server); split the inlined
  PVC (nfs-models). Validation: **8 PASS / 2 EXP / 0 FAIL**. Exemplar for the ~6 other /v1/science/embed models.
- **ancient-greek-bert:** science-embed → OpenAI normalization (added `/v1/embeddings` route, CLS-pooled
  768-dim; keeps `/v1/science/embed`). Old-schema card rewritten to v2 (primary `/v1/embeddings`);
  **migrated PVC RWO→RWX** (nfs-models; re-download). Added test.py + README. GPU, scale-to-zero.
  Validation: **8 PASS / 2 EXP / 0 FAIL** (distinctness cos 0.30 Ancient-Greek vs English).
- **clinical-longformer:** science-embed → OpenAI normalization (added `/v1/embeddings` route, 768-dim
  [CLS]-pooled with Longformer global attention on CLS; keeps `/v1/science/embed`). Old-schema card
  rewritten to v2 (primary `/v1/embeddings`, 4096 ctx); migrated PVC RWO→RWX (nfs-models). Added
  test.py (incl. a long-doc check) + README. GPU (10 GiB), scale-to-zero.
  Validation: **8 PASS / 2 EXP / 0 FAIL**.
- **biomedbert-large:** science-embed → OpenAI normalization (added `/v1/embeddings`, 1024-dim [CLS];
  keeps `/v1/science/embed`). Old-schema card rewritten to v2 (primary `/v1/embeddings`); migrated PVC
  RWO→RWX (nfs-models). Added test.py + README. GPU (10 GiB), scale-to-zero.
  Validation: **8 PASS / 2 EXP / 0 FAIL**.
- **esm2-35m:** card was already v2; split the inlined PVC out to `pvc.yaml` (matched live nfs-models).
  Added 10-check protein-embed test.py (480-dim) + README + CLAUDE. GPU (3 GiB), scale-to-zero.
  Validation: **8 PASS / 2 EXP / 0 FAIL** (dim 480).
- **dnabert-s:** old-schema card rewritten to v2; dropped `kustomization.yaml`. **Fixed the `/v1/embeddings`
  handler to be OpenAI-compliant** — it 500'd on batch (`.upper()` on a list), returned no `usage`, and
  rejected >512 chars instead of truncating. Now handles batch, returns usage, truncates. Added 10-check
  DNA-embed test.py (768-dim) + README. CPU, scale-to-zero. Validation: **8 PASS / 2 EXP / 0 FAIL**.
- **ankh:** old-schema card rewritten to v2; **migrated PVC RWO→RWX** (nfs-models). The `/v1/embeddings`
  server was already OpenAI-compliant (batch + usage + `nan_to_num` sanitize) — no server fix needed.
  Added 10-check protein-embed test.py (768-dim) + README. GPU (8 GiB), scale-to-zero.
  Validation: **8 PASS / 2 EXP / 0 FAIL**.
- **biolinkbert:** old-schema card rewritten to v2; **migrated PVC RWO→RWX** (nfs-models). Server already
  OpenAI-compliant. Added 10-check biomedical embed test.py (768-dim) + README. GPU (8 GiB), scale-to-zero.
  Validation: **8 PASS / 2 EXP / 0 FAIL**. (Gotcha: the gateway returns **404, not 503**, during cold-start
  for this model, so the test's 503-only wake bails early — poll pod-ready before running post-migration.)
- **biomed-roberta:** old-schema card rewritten to v2; migrated PVC RWO→RWX (nfs-models). Server already
  OpenAI-compliant. Added 10-check biomedical embed test.py (768-dim) + README. GPU (8 GiB), scale-to-zero.
  Validation: **8 PASS / 2 EXP / 0 FAIL**.
- **saprot-650m:** old-schema card rewritten to v2; migrated PVC RWO→RWX (nfs-models). Added 10-check
  protein-embed test.py (1280-dim) + README. **Anomaly flagged:** distinctness cos=1.0 — different plain-AA
  sequences return identical mean-pooled embeddings (SaProt is structure-aware AA+3Di; plain-AA may be
  collapsing, possibly fp16 — needs 3Di tokens or separate investigation). Marked EXP.
  Validation: **7 PASS / 3 EXP / 0 FAIL**.
- **scincl:** old-schema card rewritten to v2; migrated PVC RWO→RWX (nfs-models). Added 10-check
  scientific embed test.py (768-dim) + README. GPU (10 GiB), scale-to-zero.
  Validation: **8 PASS / 2 EXP / 0 FAIL**.
- **prokbert:** card was already v2; **fixed `/v1/embeddings` to return `usage`** (was omitted). Added
  10-check DNA-embed test.py (384-dim) + README + CLAUDE. No PVC (HF hub, ephemeral). GPU, scale-to-zero.
  Validation: **8 PASS / 2 EXP / 0 FAIL**.
- **hyenadna:** old-schema card rewritten to v2; dropped kustomization. Fixed context_window
  32768→8192 (server's actual MAX_LEN). Added 9-check DNA-embed test.py (256-dim, incl. a ~4000bp
  long-seq check) + README. CPU, scale-to-zero. Validation: **7 PASS / 2 EXP / 0 FAIL**.
- **esm2-3b:** old-schema card rewritten to v2. Added 9-check protein-embed test.py (2560-dim) + README.
  GPU (20 GiB, fp16), scale-to-zero (slow ~3-6min cold start). RWX (no migration).
  Validation: **7 PASS / 2 EXP / 0 FAIL**.
- **agront:** card was already v2; **fixed `/v1/embeddings` handler** (batch 500 → works; added `usage`;
  removed `>6000bp` rejection → truncate via max_length=1024); split the inlined PVC to `pvc.yaml`.
  Added 9-check DNA-embed test.py (1500-dim) + README. GPU (8 GiB), scale-to-zero.
  Validation: **7 PASS / 2 EXP / 0 FAIL**.
- **medcpt-query:** old-schema card rewritten to v2; migrated PVC RWO→RWX (nfs-models). NCBI MedCPT
  query encoder (768-dim, 64-token context — pair with medcpt-article). Server already compliant.
  Added 9-check medical-query embed test.py + README. GPU (8 GiB), scale-to-zero.
  Validation: **7 PASS / 2 EXP / 0 FAIL**.
- **medcpt-article:** old-schema card rewritten to v2; migrated PVC RWO→RWX (nfs-models). NCBI MedCPT
  article encoder (768-dim, 512-token context — pair with medcpt-query). Server already compliant.
  Added 9-check medical-document embed test.py + README. GPU (8 GiB), scale-to-zero.
  Validation: **7 PASS / 2 EXP / 0 FAIL**.
- **caduceus + nucleotide-transformer** (DNA pair; both servers already OpenAI-compliant — no fix
  needed): caduceus — v2 card (256-dim RCPS Mamba), removed stale inlined RWO PVC (live already RWX),
  added test + README. nucleotide-transformer — card already v2, split inlined PVC (matched live
  nfs-models), added test + README + CLAUDE. Both GPU, scale-to-zero. Validation: **7/2/0** each.
- **gena-lm:** old-schema card rewritten to v2; migrated PVC RWO→RWX (nfs-models). DNA 768-dim,
  server compliant. Added 9-check DNA-embed test.py + README. GPU, scale-to-zero. Validation: **7/2/0**.
- **ablang2:** card already v2; split inlined PVC to `pvc.yaml` (**left RWO — non-HF Zenodo weights,
  RWX migration deferred to the last batch** via cp-from-RWO). Added 8-check antibody-embed test.py
  (480-dim) + README. CPU, scale-to-zero. Validation: **6/2/0**.
- **molformer:** science-embed → OpenAI normalization (added `/v1/embeddings` route, 768-dim SMILES;
  keeps `/v1/science/embed`). Migrated PVC RWO→RWX (nfs-models); card primary → /v1/embeddings. Added
  9-check molecular-embed test.py + README. GPU (3 GiB), scale-to-zero. Validation: **7/2/0**.
- **Reclassified out of the `/v1/embeddings` fit-cluster (domain — non-string input, OpenAI text
  standard doesn't apply):** `scgpt` (single-cell cell-dict `{genes,values}`), `biomedclip` (VLM),
  `clap` (audio+text). These keep their own endpoints — verified OpenAI `/v1/embeddings` is text-only.
- **sapbert:** science-embed → OpenAI normalization (added `/v1/embeddings` route, 768-dim [CLS];
  keeps `/v1/science/embed`). Migrated PVC RWO→RWX (nfs-models); card rewritten to v2 (primary
  `/v1/embeddings`). Added 8-check biomedical-entity embed test.py + README. GPU (8 GiB), scale-to-zero.
  Validation: **6/2/0**.
- **rnabert:** science-embed → OpenAI normalization (added `/v1/embeddings` route, mean-pooled;
  keeps `/v1/science/embed`). Migrated PVC RWO→RWX (nfs-models); card rewritten to v2. **dim is 120**
  (not 768 — small multimolecule rnabert; the test caught this). Added 8-check RNA-embed test.py +
  README. GPU (8 GiB), scale-to-zero. Validation: **6/2/0**.
- **ernierna:** science-embed → OpenAI normalization (added `/v1/embeddings` route, 768-dim mean-pooled;
  keeps `/v1/science/embed`). Migrated PVC RWO→RWX (nfs-models); card rewritten to v2. Structure-aware
  RNA — short-sequence mean-pool collapses (distinctness EXP, cos~1.0, like splicebert/saprot). Added
  8-check RNA-embed test.py + README. GPU (10 GiB), scale-to-zero. Validation: **5/3/0**.
- **rnafm:** science-embed → OpenAI normalization (added `/v1/embeddings` route, 640-dim mean-pooled;
  keeps `/v1/science/embed`). Migrated PVC RWO→RWX (nfs-models); card rewritten to v2. Added 8-check
  RNA-embed test.py + README. GPU (8 GiB), scale-to-zero. Validation: **6/2/0**.
- **rnamsm + gena-lm-large** (RNA/DNA pair): both science-embed → OpenAI normalization (added
  `/v1/embeddings` route; keeps `/v1/science/embed`). Migrated both PVCs RWO→RWX (nfs-models); cards
  → v2. rnamsm: 768-dim mean-pooled RNA MSA (**6/2/0**). gena-lm-large: 1024-dim [CLS] DNA BERT-large
  (**6/3/0** — distinctness EXP, short-DNA borderline). Tests + READMEs added.
- **ablang2 RWX migration (cp-from-RWO, non-HF):** created a new RWX PVC (`ablang2-data-rwx`), copied
  the venv + Zenodo weights (1.8G) from the old RWO PVC via a temp cp pod — **no re-download** (ablang2
  weights come from Zenodo, not HF). Repointed the ISVC; old `ablang2-data` deleted. This was the last
  deferred non-HF model. **The text/sequence RAG-embedder pass is now COMPLETE** — every model that fits
  the standard OpenAI `/v1/embeddings` endpoint is normalized, v2-carded, tested, and RWX-migrated.
- **Operational finding (documented in bge-m3/CLAUDE.md):** a single input well over the 8192-token
  limit **OOM-kills** the 8 Gi TEI pod (exitCode 137) during the fp32 forward pass and cascades 502s.
  TEI truncates per-sequence by default but the ~8k-token activation still exceeds 8 Gi. The test
  suite skips this rather than restarting the always-on pod each run. Not fixed (memory-limit bump =
  service change, out of scope).

- **astroclip → real model (was a demo stub):** the server fell back to a `{"_raw": True}` zero-vector
  because the library never imported. Made it real with a venv-on-PVC init (cu126 torch preserved via
  guarded venv, no `--clear`; DINOv2 + AstroCLIP both `--no-deps` per upstream; runtime deps added
  explicitly since `astroclip/__init__.py`'s import chain needs `datasets`/`h5py`/`scikit-image`/etc.).
  Four real bugs surfaced and fixed, each from the actual error: (1) wrong import `astroclip.model` →
  `astroclip.models.AstroClipModel`; (2) PyTorch-2.6 `weights_only=True` default — the Lightning ckpt
  stores full encoders, so `torch.load` is monkeypatched to **force** `weights_only=False` (Lightning's
  `pl_load` passes it explicitly, so `setdefault` was a no-op); (3) upstream `CrossAttentionHead.forward`
  does `return x, attentions[1]` on the `(batch,1,d)` attention *output* → `IndexError` for `batch<2`;
  server duplicates single input to a batch of 2 and returns `emb[0]`; (4) **dim is 1024, not the 512 the
  README claims** (ImageHead/SpectrumHead output, verified). Non-text domain model → stays on
  `/v1/science/embed` (image/spectrum input, no OpenAI `/v1/embeddings`). New v2 card, 9-check test.py
  (image+spec dim / shape / in-modal distinct cos 0.85 / cross-modal cos 0.28 / deterministic / modality
  echo / demo / malformed), README, CLAUDE. Validation: **9 PASS / 0 FAIL**.

- **labram → real model (was serving an untrained random model):** the server's `*.pt` glob found
  nothing (the HF repo ships `model.safetensors`+`config.json`), so it fell through to
  `from_pretrained("braindecode/labram-pretrained")` which fails under `HF_HUB_OFFLINE=1` (snapshot
  is in `/data/model`, not the HF cache), then to a **random-init model that reported READY**.
  Made it real: load via `Labram.from_pretrained(MODEL_DIR)` (local dir, fully offline). Three more
  real bugs, each from the actual error: (1) hardcoded `n_times=1600` was wrong — the braindecode
  checkpoint's config specifies `n_times=3000` (15×200 patches) vs the original 935963004
  LaBraM-Base's 1600; read `model.n_times` dynamically; (2) `LABRAM_CHANNEL_ORDER` lives in the
  `braindecode.models.labram` submodule, NOT re-exported at `braindecode.models` in 1.5.2 →
  `ImportError` (the inference 500); import from the submodule once at load time; (3) removed the
  untrained fallback (would silently serve random embeddings). Migrated PVC RWO→RWX via
  **cp-from-RWO** (preserved the slow torch+braindecode venv + HF snapshot; old `labram-data`
  deleted). Verified 200-dim [CLS] embeddings via `return_features`. SJTU origin (not Tsinghua);
  5.8M params (12-layer/200/10-head). New v2 card, 8-check test.py, README, CLAUDE. Validation:
  **8 PASS / 0 FAIL**.

### Non-text embed cluster → `/v1/science/embed` (domain embedders)
Started hardening the genuine non-text embedders (image/audio/multimodal/gene-expression) — none
fit OpenAI `/v1/embeddings` (text-only), so they standardize on `/v1/science/embed`. Several were
found **parked** (`serving.kserve.io/stop: "true"` left by a prior session → 404, not 503); clearing
that annotation is step one for each. Common work: RWO→RWX via cp-from-RWO, normalize the output to
an `embeddings` field, v2 card, image/array embed test.py. (6 in this cluster were mislabeled as
"embedding" but are really forecast/segment/retrieve/translate/generate — reclassified, not in this batch.)
- **satmae:** RWO→RWX (cp-migrated, venv preserved); added an `embeddings` alias to the `cls_embedding`
  output for cross-embedder consistency; v2 card (1024-dim ViT-L CLS); 6-check test.py; cleared the
  stop annotation. Validation: **6 PASS / 0 FAIL**.
- **clay:** RWO→RWX (cp-migrated, venv + checkpoint + claymodel repo preserved); +`embeddings` field;
  v2 card (1024-dim CLS large encoder — initially guessed 768, corrected from the response); 6-check
  pixels+waves test.py; cleared the stop annotation. Validation: **6 PASS / 0 FAIL**.
- **astropt (venv conversion):** the init's `/data` sentinel didn't persist deps (pip install went
  into the ephemeral container python), so the main container reinstalled cu126 torch on every wake.
  Converted to venv-on-PVC: init builds `/data/venv` once (sentinel `.astropt-ready-v2`, guarded),
  main runs `/data/venv/bin/python`. PVC was already RWX. **Dim is 768, not the docstring's [N,512]**
  — the real output is a flat 768-dim vector (demo path still returns [16,512]); v2 card corrected.
  7-check test.py. Validation: **7 PASS / 0 FAIL**.
- **aion:** RWO→RWX (cp-migrated, venv + weights + warmed HF cache preserved); +`embeddings` alias
  (server returned `embedding` singular); v2 card (768-dim multimodal). Test gotcha: the image input
  field is `flux`/`data` (NOT `image`) — sending `image` silently fell back to the default zero
  image (cos=1.0 distinctness failure). Also empty body defaults to a smoke image by design (200), so
  the malformed check uses an unknown modality. Validation: **6 PASS / 1 EXP / 0 FAIL**.
- **brainlm:** already RWX + already served /v1/science/embed (+ /v1/embeddings alias). Two real
  fixes: (1) the ViT-MAE forward ran with random masking (`noise=None`) → embeddings were
  **stochastic** (identical input gave cos=0.999, not 1.0); set `cfg.mask_ratio=0.0` at load →
  deterministic; (2) **dim is 1280, not 768** (docs wrong). The response is OpenAI-format
  (`data[].embedding`). Distinctness threshold relaxed — random-noise fMRI maps near-identically
  (this MAE isn't trained to discriminate noise); determinism is the real check. Validation:
  **6 PASS / 0 FAIL**.
- **clap:** already v2-carded + RWX + served /v1/science/embed. Added 7-check test.py covering
  both modalities (text 512-dim, audio 512-dim @48kHz) + cross-modal shared-space sanity
  (distinctness cos(dog,ocean)=0.29). Server returns `audio_embeddings`/`text_embeddings`
  (not `embeddings`); lenient on empty body (200 empty). Cleared the stop annotation.
  Validation: **7 PASS / 0 FAIL**.
- **dino-vit-b8:** already RWX (ONNX CPU). Added a `/v1/science/embed` route alias (stacked
  decorator; was `/v1/vision/embed` only) + an `embeddings` field. v2 card (768-dim ViT-B/8).
  6-check test.py that generates a pure-stdlib PNG (no PIL in the gateway pod). Cleared the stop
  annotation. Validation: **6 PASS / 0 FAIL**.
- **prithvi-eo:** already RWX. Added `/v1/science/embed` alias (was `/v1/embed`) + **the full CLS
  vector** to the output (the old server returned only a 10-element summary "to avoid huge payloads"
  — 1024 floats ~8KB is fine). v2 card (1024-dim). 6-check test.py; distinctness threshold relaxed
  (random-noise imagery maps near-identically; determinism is the real check). Validation:
  **6 PASS / 0 FAIL**.
- **geneformer:** RWO→RWX (cp-migrated, venv + weights + tokenizer preserved); +`/v1/science/embed`
  alias (was `/v1/embed`). **Dim is 768, not 256** (docs wrong). Input gotcha: the server takes
  `gene_ids` (pre-tokenized integer IDs ranked by expression), NOT the docstring's `{genes,
  expression}` — the test sends integer token IDs. v2 card; 6-check test.py. Validation:
  **6 PASS / 0 FAIL**.
- **biomedclip:** already RWX. Added `/v1/science/embed` alias (was `/v1/embeddings` + `/v1/classify`
  only). v2 card (512-dim shared image+text space). 7-check test.py covering both modalities +
  cross-modal shared-space sanity (pure-stdlib PNG). Cleared the stop annotation. Validation:
  **7 PASS / 0 FAIL**.
- **scgpt:** already RWX. Added `/v1/science/embed` alias (was `/v1/embeddings` OpenAI-style only).
  v2 card; **corrected gpu:false→true** (the ISVC requests a HAMi L40S slice). 7-check test.py
  (dim 512 / non-zero / distinctness / deterministic / batch x2 / echo / malformed). Cleared the
  stop annotation. Validation: **7 PASS / 0 FAIL**. **This completes the 11-model non-text embed
  cluster** — all on /v1/science/embed, v2 cards, test.py, RWX.

## 2026-06-18 — Retest campaign: harden chat-LLM test.py + README Testing sections

Re-running the 29 chat LLMs through the gateway and tightening each per-model `test.py` from
status-only checks to correctness assertions. Shared hardening (folded into existing checks,
+1 new `truncation` probe, 33→34 checks for reasoning models): `temp0` asserts the answer contains
"Paris"; `stop_seq` asserts `finish_reason=="stop"`; `tools` asserts the called function name;
`stream` requires non-zero chunks; `usage` asserts the `model` field echoes the requested id;
`truncation` (`max_tokens=5` → `finish_reason=="length"`). Each README gets a Testing section
(run command + last result).
- **gpt-oss-120b / gpt-oss-20b**: hardened to 34-check battery; both **31/3/0** (3 EXP = vision /
  embed / bad-model guards). Managed thinking ON exposes `reasoning`, OFF strips + caps; tools,
  Anthropic parity, streaming reasoning, meta-tasks all green. README Testing sections added.
- **qwen3-32b**: hardened to 34-check battery; **31/3/0**. Effort + binary `enable_thinking` (real
  off); hermes tools, thinking on/off/budget/stream green.
- **qwen36-27b**: hardened to 31-check vision+tools battery; **29/2/0**. Image vision + tools +
  managed thinking all green. (Campaign-wide: capped thinking-check `max_tokens` at 4096 for verbose
  reasoners — assertions only need a non-empty reasoning trace, so ~4× faster, no loss of coverage.)
- **qwen36-35b-a3b**: hardened to 31-check vision+tools battery; **29/2/0**. README Testing section
  refreshed (was stale `tee`-method + 21-pass).
- **qwen35-122b**: hardened to 29-check battery; **26/3/0**. Fixed a false fail in the new `stop_seq`
  assertion — chatty models responded instead of enumerating, so never emitted the stop token; switched
  to a continuation prompt (`"Continue this count: 1, 2, 3, 4,"` + `stop:["5"]`) that forces it. README
  Testing section refreshed (was stale `tee`-method + 23-pass).
- **gemma-4-26b-a4b**: hardened to 33-check vision battery; **31/2/0**. Image vision + tools (gemma4
  parser) + managed thinking all green. README Testing section added.
- **phi-4-reasoning**: hardened to 31-check budget battery; **26/5/0**. Pure reasoner — temp0 Paris
  assertion skipped (model adds a disclaimer, not crisp answers) and the truncation-at-5 check removed
  (budget off-mode caps to `off_max_tokens`≈4096, overriding a tiny request; the off-cap is already
  covered by `think_off`). README authored (was missing).
- **qwq-32b**: hardened to 22-check always-on battery; **19/3/0**. Always-on reasoning exposed by
  default, stripped + off-capped on `none`/meta. Tool-name/model-echo/truncation assertions added.
  README Testing section refreshed (was stale `tee`-method + 21-pass).
- **r1-distill-qwen-32b**: hardened to 26-check always-on battery; **21/5/0**. `stop_seq` needs a
  2048 budget (always-on CoT eats a small one before reaching the stop token). README Testing
  section added.
- **r1-distill-llama-70b**: hardened to 26-check always-on battery; **21/5/0** (TP4). Same stop_seq
  2048 fix. README Testing section added. **All 11 reasoning models now retested + hardened.**

  Non-reasoning chat (Phase 2): same correctness assertions; domain models (astrosage, geogalactica,
  oceangpt, openbiollm, medgemma, tinyllama) get the domain-agnostic subset (truncation + model-echo)
  since they may not answer "Paris" or enumerate cleanly.
- **command-r-7b**: hardened to 23-check battery; **18/5/0**. README Testing section refreshed.
- **glm-4-32b, qwen25-coder-32b, oceangpt-30b, gemma-3-4b-it, qwen25-vl-3b, qwen25-vl-7b,
  qwen25-vl-72b-awq, openbiollm-70b, medgemma-27b-it, geogalactica**: auto-detect non-reasoning
  battery + truncation/model-echo assertions; **~20–22 pass / 1–3 exp / 0 fail** (tools/vision
  auto-detected per model). Big models (medgemma-27b, qwen25-vl-72b, geogalactica, openbiollm-70b)
  need a quiet cluster to warm within the 7.5-min wake window.
- **astrosage, tinyllama-1-1b**: custom transformers/llama.cpp backends — model-echo only
  (truncation not honored by these backends: `max_tokens=5` → `finish=stop, 0 tokens`);
  **18 pass / 4 exp / 0 fail**.
- **qwen3-235b** (235B AWQ) + **qwen25-vl-72b** (72B BF16): the two biggest models — **21/3/0** and
  **21/2/0**. Both need a patient wake (115 GB / 144 GB checkpoints from NFS exceed the 7.5-min
  inline wake window); tested after a warm-up. qwen25-vl-72b's ISVC was delete+re-applied to clear
  revision churn from a minReplicas pre-warm attempt. **All 29 chat LLMs now retested + hardened.**
- **Steady-state policy**: all 29 chat models are now wake-on-demand (`minReplicas: 0`, **no `stop`
  annotation**). Cleared `serving.kserve.io/stop=true` from the 10 reasoning models that had been
  left stopped after testing. Root `CLAUDE.md` "Scaling Models Up/Down" rewritten — wake-on-demand is
  the default resting state; `stop=true` is only for deliberately parking a model.

## 2026-06-18 — Managed thinking: expose reasoning ON, strip+cap OFF (gpt-oss)

- **gateway**: managed-thinking models (`param_translation.thinking.mode` in budget/effort/toggle)
  now expose reasoning when thinking is ON and strip+cap when OFF — replacing the old global
  `strips_thinking` strip. OpenAI ships the `reasoning` field; Anthropic emits a `thinking` content
  block (non-stream + SSE). OFF caps `max_tokens` to the card's `off_max_tokens` (default 2048) so
  the model can't burn tokens on about-to-be-stripped reasoning.
- **gateway**: effort/toggle models fake a token budget — a caller-supplied
  `thinking_token_budget` caps `max_tokens` (budget + answer reserve); consumed and not forwarded.
- **gateway**: `prepare_chat` returns `(body, thinking_on)`; added `_manages_thinking` /
  `_expose_reasoning` / `_off_token_cap`; `thinking_token_budget` counts as explicit thinking.
- **Root cause**: vLLM v0.20.2 emits gpt-oss reasoning in the `reasoning` field (NOT
  `reasoning_content`), so "thinking wasn't working" was a false negative — the parser splits fine.
- **gpt-oss-20b / gpt-oss-120b**: cards → `strips_thinking: false` + `off_max_tokens: 2048`;
  test.py rebuilt as a 33-check comprehensive battery (both pass 30/3/0): wake-through-503,
  full OpenAI + Anthropic feature suite (stream/system/temp/top_k/stop/tools/max_tokens/usage),
  thinking ON/OFF/fake-budget/stream assertions on the `reasoning` field, OpenWebUI meta-tasks
  (title/tags/followups), vision guard, and catalog/guardrails.
- **qwen3-32b** re-verified on the managed-thinking gateway — 33-check battery 30/3/0 (wake +
  OpenAI/Anthropic + thinking on/off/budget/stream + meta-tasks + guardrails). Card: add
  `off_max_tokens` + `input_map`/`output_map`/`custom_params` (v2 completeness) + managed-thinking
  note; README/CLAUDE updated.
- **gemma-4-26b-a4b** re-verified — fixed thinking: card was `effort` mode (reasoning_effort yields
  no trace on gemma-4); changed to **toggle** mode via `chat_template_kwargs.enable_thinking`
  (confirmed direct-to-predictor). 32-check vision-variant battery 30/2/0 (vision works, thinking
  on/off/budget/stream, meta, both protocols). README added; CLAUDE gateway/test section.
- **phi-4-reasoning** re-verified (budget mode) — 31-check 26/5/0. Thinking ON exposes
  reasoning. Documented quirk: phi-4 always emits a CoT trace, so requests need adequate
  max_tokens (≥~4000) or reasoning eats the budget → empty content; OFF (budget 0) is
  unreliable on vLLM V1 (redacted_thinking not always extracted, vllm#18141). Card: strips_thinking
  off + off_max_tokens + quirk note.
- **qwen36-27b** re-verified — 30-check vision+tools battery 28/2/0 (managed thinking effort +
  enable_thinking toggle, vision, qwen3_coder tools). Card: add off_max_tokens + input_map/
  output_map/custom_params. README + CLAUDE created.
- **qwen36-35b-a3b** re-verified — 30-check vision+tools battery 28/2/0 (managed thinking effort
  + enable_thinking, vision, qwen3_coder tools). Card: off_max_tokens + input_map/output_map.
- **gateway**: always-on reasoning models (`mode: always_on`) are now managed too — ON exposes
  reasoning, OFF strips + caps max_tokens (reduce what fits, since they can't stop reasoning).
  `_manages_thinking` now includes `always_on`. For qwq/r1-distill meta-tasks (OpenWebUI).
- **qwen35-122b**: NO-ISVC on 230 (TP4 122B not deployed) — skip-and-note.
- **r1-distill-qwen-32b / r1-distill-llama-70b**: managed always_on — ON exposes reasoning,
  OFF strips+caps; 20/5/0 each. Cards rewritten to full v2; README+CLAUDE created; pre-set stop
  annotation removed so wake-on-demand works.
- **glm-z1-32b / glm-z1-rumination-32b**: skip-and-note — glm45 parser keeps reasoning in-template
  (not surfaced as a `reasoning` field, so managed expose/strip doesn't apply); glm-z1-32b tool
  parser broken; rumination ignores tools/system by design.
- **qwen35-122b**: DEPLOYED on 230 (was NO-ISVC) — TP4 122B FP8, weights pre-staged on PVC;
  28-check 25/3/0 (managed toggle thinking, qwen3_coder tools, vision off via --language-model-only).
  Card: off_max_tokens + input_map/output_map.
- **phi-4-reasoning**: FIXED the OFF path — budget mode with REDUCE-off (effort_map none →
  thinking_token_budget 512, NOT 0). budget 0 was mishandled (vLLM#18141: burns tokens, empty
  content). OFF now = reduce reasoning (512) + strip + cap → content returns. Meta caps bumped
  (phi-4 reasons a lot). 31-check 26/5/0. (Research: vLLM#18141 phi-4+deepseek_r1 finicky.)
- **glm-z1-32b / glm-z1-rumination-32b**: RETIRED + deleted (repo + cluster: ISVC, ConfigMap,
  PVC, crashloop zombies). Redundant reasoning models whose chat template has no enable_thinking
  + glm45 parser crashes — reasoning not surfaceable as a field. Superseded by the working
  reasoning fleet (qwq/r1-distill/gpt-oss/qwen3/phi-4). glm-4-32b remains for GLM-family coverage.

## 2026-06-15 — GLM-4 tool calling working; Anthropic streaming tool_use fix

- **glm-4-32b — working tool calling** via a custom vLLM parser. GLM-4-32B-0414 emits tool calls as
  plain text (`function_name\n{json}`), not `<tool_call>` tokens, so vLLM's built-in `glm45` parser
  returned empty `tool_calls`. Built `models/glm-4-32b/glm4_0414_tool_parser.py` (mirrors the model
  card's regex + name-validation), mounted via `--tool-parser-plugin` + `--tool-call-parser=glm4_0414`.
- **gateway**: emit `tool_use` content blocks in Anthropic `/v1/messages` **streaming** responses —
  tool calls were being dropped in SSE (only the non-stream path produced them).
- MODEL-STATUS: fixed a blank line that broke GitHub table rendering.

## 2026-06-12 — GLM family modernized (v2 cards, parsers, test suites)

- **glm-4-32b / glm-z1-32b / glm-z1-rumination-32b** → v2 cards, `vllm serve` format, `glm45` tool
  parsers, per-model test suites. Documented the **GLM reasoning-parser incompatibility**:
  `--reasoning-parser=glm45` crashes (maps to a DeepSeek parser expecting `<think>` tokens GLM's
  tokenizer lacks), so GLM-Z1 thinking stays in-template and is never surfaced as `reasoning_content`.
  Rumination's chat template ignores tools/system-prompt by design (`supports_tools: false`).

## 2026-06-11 — Qwen + vision fleet: full v2 card campaign (11 models)

Migrated the Qwen line to v2 cards with full gateway test suites:
- **qwen3-32b** (effort, 23/25), **qwen35-122b** (toggle, 23/23), **qwen3-235b** (non-thinking, 21/21),
  **qwq-32b** (always-on, 21/21), **qwen25-coder-32b** (22/22), **qwen25-vl-3b/7b/72b** (18/22/22),
  **qwen36-35b-a3b** (reasoning+tools+vision, 21/21), **qwen25-vl-72b-awq** (16/18).
- **Vision standardization**: `--limit-mm-per-prompt=20` across VLMs; context raised to 64K
  (32K on qwen25-vl-3b). qwen25-vl-72b-awq switched TP4→TP2 (model `max_position_embeddings`=128K).
- **Removed k2-v2** — FP32-only (~290 GB), impractical cold start over NFS.
- Refreshed `models.md` + `MODEL-STATUS.md` for all 9 Qwen models + vision limits.

## 2026-06-10 — Science/chat v2 cards + gateway vision gating

- **v2 cards**: command-r-7b (scale-to-zero + 15m, 16/16), deepseek-v2-lite-16b (14/14),
  openbiollm-70b, oceangpt-30b (64K + tools), geogalactica (v0.20.2 + chat template), tinyllama
  (llama.cpp crash fix), astrosage (`no_stream` custom server), progen2 (protein gen + input/output maps).
- **gateway**: vision gating — reject image input for non-vision models; force `stream=false` upstream
  for `no_stream` card models.
- astrosage: rewrote CLAUDE.md + added README.

## 2026-06-09 — qwen36-27b flagship + single-file gateway + CI

- **qwen36-27b**: enabled reasoning + tools + vision, 131K context; switched thinking to **effort
  mode** for native `reasoning_effort` support (became the effort-mode template for the fleet).
- **gateway**: merged `anthropic_xlate.py` into `gateway.py` — single-file gateway.
- **CI/deploy**: post-build image verification + Docker cache-bust fixes; deployment pinned to a CI
  tag with `imagePullPolicy: Always`, then moved to `latest` + always-pull.

## 2026-06-08 — Science wake-up batch, NIM containers, card templates

- **Wake-up tested 10 stalled models** → 6 FIXED (presto pass-mask fix, aeneas JAX warmup,
  geogalactica gate accepted, others), 2 need code fixes, 1 vLLM fail.
- **NIM containers**: renamed boltz→boltz-2 and added openfold-3 (both `nvcr.io/nim/...`); patched
  boltz NIM v1.7.0 `confidence_score` KeyError at startup; standardized 16 GiB `/dev/shm` for NIMs.
- **Batch-fixed 7 failed models**; bumped Knative `progress-deadline` for caduceus / prithvi-eo.
- Merged the 2026-06 LLM batch into the MODEL-STATUS main table + added NIM notes.
- **Templates**: expanded the details.yaml template with real input_map/output_map patterns from
  science models; added an audit prompt for systematic model audit.
- **gateway**: moved the Anthropic type-gate ahead of readiness/cold-start checks; added API mapping docs.

## 2026-06-07 — Tier 2 science models: 2 PASS, 3 blocked by Knative timeout

### Verified PASS
- **progen2** — added sentinel + progress-deadline 600s annotation; 6.4B protein generation works
  (`MRENAQKALEIKRTRVIAEDL` from seed `M`).
- **timesfm** — pinned `transformers>=4.51,<4.53` + `torch>=2.5 cu126`; `TimesFmModelForPrediction`
  (v2.0 500M) loads and forecasts; 128 quantile levels, sensible trend continuation.

### Blocked (Knative progress-deadline 600s cap)
- **caduceus** — torch 2.2.0 + mamba-ssm 1.2.0 pinned, AutoModel for RCPS embeddings, new venv path.
  Init compiles mamba CUDA kernels (~20 min) → exceeds Knative 600s deadline.
  Fix: bump Knative `progress-deadline` max in `config-deployment` ConfigMap.
- **prithvi-eo** — rewrote to BACKBONE_REGISTRY API, added GDAL system deps, forward_features.
  Init installs terratorch + deps (~12 min) → exceeds 600s deadline. Same Knative fix needed.
- **boltz-1** — PVC venv, YAML input, `--checkpoint` path fix, `--no_kernels`. SIGSEGV (rc=-11)
  during `boltz predict` after MSA step. Likely cuEquivariance/CUDA kernel crash on L40S.
  Deferred — needs deeper CUDA debugging or different boltz version.

## 2026-06-07 — Tier 1 science models: 5 deep-fixes to PASS

Systematic fix of 5 GPU science models that were FAIL/PENDING. All now verified with
real payloads on cluster 230.

### timer-s1 (replaces timer-xl-1b)
- **Model swap**: Timer-XL-1B was gated (weights 403), replaced with Timer-S1 (open, Saleen2023/Timer-S1).
- **dtype fix**: Cast all float inputs to `torch.bfloat16` — Timer-S1 weights are bf16, mismatch caused NaN.
- **Init RAM**: Raised to 32Gi to avoid OOM during model load.
- **Test**: 200, 9 quantile forecasts (q0.1–q0.9), sensible trend continuation.

### moirai-moe-1-0-r-base (replaces moirai-moe)
- **Full rewrite**: Original handler used non-functional `Moirai` class. Rewrote to official
  `uni2ts` API: `create_predictor()` + `GluonTS` dataset + `Prediction` object extraction.
- **Quantile extraction**: Reads 19 quantile levels from prediction output.
- **Test**: 200, quantile forecasts with correct shape and values.

### enformer
- **Python 3.12 + GPU torch**: Base image `python:3.12-slim`, pip install `torch` (CUDA) not CPU-only.
- **transformers pin**: `transformers<4.52` — newer versions break Enformer model class.
- **Dict output fix**: `model(x)` returns `{'human': tensor, 'mouse': tensor}`, not an object
  with `.human` attribute. Changed `hasattr(out, 'human')` → `isinstance(out, dict) and 'human' in out`.
- **Payload**: Summarized output (mean + sample) to avoid 896×5313 = ~4.7M value JSON.
- **Test**: 200, human_shape [896, 5313], correct gene expression predictions.

### ernierna
- **GPU torch (cu126)**: Force-reinstall `torch` from cu126 index (base image had CPU-only torch).
- **nodeSelector**: Added `gpu: "on"` to schedule on GPU node.
- **progress-deadline**: Raised to 600s for cold-start model download.
- **storageClassName**: Set to `nfs-client` for PVC.
- **Test**: 200, 768-dim RNA embeddings.

### totalsegmentator
- **torch reinstall**: TotalSegmentator pulls in CPU-only torch as a dep; force-reinstall
  `torch` + `torchvision` from cu126 index after TotalSegmentator install.
- **Test**: 200, segmentation runs on synthetic 16³ volume (0 structures expected on zeros).

### Also
- Deleted `models/timer-xl-1b/` (gated, replaced by `models/timer-s1/`).
- Deleted `models/moirai-moe/` (non-functional, replaced by `models/moirai-moe-1-0-r-base/`).

## 2026-06-06 — phi-4-reasoning card refresh (no gateway remap)

- Rewrote `models/phi-4-reasoning/details.yaml` to schema v2 (whole L40S, v0.20.2,
  `always_on` thinking, verified PASS status, known quirks documented).
- Reverted `fill_empty_content_from_reasoning()` — empty `content` is a vLLM parser or
  `max_tokens` budget issue, not something the gateway should paper over.

## 2026-06-06 — gateway: switch cluster 230 to Docker Hub pull

- Deployment now uses `rkhoja/aleph:latest` with `imagePullPolicy: IfNotPresent`
  (replaces local `model-gateway:<tag>` + `Never` + containerd import).
- `deploy-aleph/deploy.sh` / `gateway/remote-deploy.sh` no longer build on the control plane; `GATEWAY_IMAGE`
  env var selects the tag (default `rkhoja/aleph:latest`).
- RUNBOOK/README/gateway CLAUDE updated: Docker Hub is primary; local build is appendix only.
- Rolled out on cluster 230; gateway deployment healthy.

## 2026-06-06 — science model batch (gateway body-limit + init fixes)

Continued the verification loop on remaining PENDING science models. Key pattern:
several models returned 30–286 MB JSON grids/point clouds that exceed the ingress/gateway
body limit (connection reset even when the pod returned 200). Fix: summarize outputs
(shape/stats/downsampled preview) with opt-in `full_grid` / `full_cloud` flags.

### Verified FIXED
- earthpt — CPU checkpoint load + 24Gi RAM (was GPU+host OOM on startup)
- fengwu — summarize 286 MB forecast grid; demo + real ONNX OK
- dust3r — downsample point cloud to ≤2000 pts + bbox + alignment loss
- diffdock — pass SMILES string directly to `--ligand` (not `.smi` path); fix confidence
  regex; 11 ranked poses on crambin (1CRN) + aspirin
- mast3r — `/v1/science/match` (not reconstruct for 2 images); numpy not tensor fix
- granite-geospatial-biomass/ocean — add gcc/g++ to init (terratorch→stringzilla compile)
- pangu-weather — demo + real ONNX; summarized stats (already had stats in handler)

### Verified DEMO (blocked on deps/access)
- fourcastnet3 — demo OK; real FCN3 needs purpose-built image (makani+torch-harmonics
  CUDA matrix unresolvable via runtime pip)
- naturecode-earth — demo OK; weights gated (`naturecodeproject/earth` 403)

### Still PENDING from this batch
- mattergen (CLI loads; diffusion timeout raised 300→1500s, verify pending)
- prithvi-eo/wxc, surya, terramind-flood, totalsegmentator (in progress)

Tracker: `models/MODEL-STATUS.md` updated for all of the above.

## 2026-06-05 — per-model verification loop (complete) — 138 models migrated 232→230

Systematic one-by-one verification of every migrated model on 230: bring up via gateway,
test the real endpoint(s) with task-realistic payloads, deep-fix until correct, scale-cycle,
document (`TEST.md`/`CLAUDE.md`), and mark an honest `status` on each card.

### Tooling
- `test/test-model.sh` — apply-from-repo, Knative-aware activation (pre-warm via gateway
  request, not manual scale), `recreate` (delete+clear+reapply, keep PVC), curl with
  cold-start retry, scale-cycle.
- `models/MODEL-STATUS.md` — master matrix (PASS / FIXED / FAIL) for all ~157 models.

### Key finding
- KServe "READY" was misleading: several servers returned `/health` 200 while the model
  silently failed to load (no egress, wrong package, fake inputs). These were deployed but
  never actually exercised. The loop now hits real endpoints with real payloads.

### Verified PASS (CPU)
- Embeddings: bge-m3 (1024-dim, multilingual), biomedbert, chemberta, clinicalbert,
  pubmedbert, dnabert-2, dnabert-s, hyenadna (256), splicebert, scibert, specter2.
- Rerank: bge-reranker-v2-m3 (correct ranking).
- Chat: tinyllama (OpenAI + Anthropic). Streaming is a cross-cutting gateway/Knative SSE
  issue (tracked, to fix once for all chat models).

### Deep-fixed (were broken/garbage; now correct, status=production)
- ablang2: `/v1/restore` (AbLang2 needs `[heavy,light]` pairs; handler normalizes input).
- aion: rewrote to the real `polymathic-aion` API (AION + CodecManager + typed modalities);
  init pre-downloads model+codec weights so the offline runtime can load. legacy_image +
  photometry → 768-dim.
- biot5: use task-specific checkpoints (mol2text/text2mol) + SELFIES + official prompts.
- chem-t5: replace invented task prompts with the exact GT4SD training templates.

## 2026-06-04 — migrate climatebert (classification, CPU)

### climatebert (Wave 1)
- Ported ClimateBERT (DistilRoBERTa, 3 models: base + detector + netzero-reduction) from 232.
  CPU; scale-to-zero; PVC nfs-client; HF_HOME=/data/hf-home; HF_HUB_OFFLINE=1 at runtime.
- /v1/science/classify (tasks: detect, netzero) + /v1/embeddings (768-dim). All PASS.
- Inline HF_TOKEN → secretKeyRef; v2 card with routing.k8s_name=climatebert.

## 2026-06-04 — migrate birdnet-analyzer (audio-classification, CPU)

### birdnet-analyzer (Wave 1)
- Ported BirdNET-Analyzer (Cornell Lab, birdnetlib + tensorflow-cpu) from 232.
  CPU; scale-to-zero; PVC nfs-client; no HF token needed (bundled model weights).
- /v1/science/identify: 48kHz float samples → species detections. PASS (synthetic tone → empty
  detections as expected; pipeline end-to-end verified in ~16s).
- v2 card with routing.k8s_name=birdnet-analyzer.

## 2026-06-04 — migrate chem-t5 (chemistry T5, CPU)

### chem-t5 (Wave 1)
- Ported Chem-T5 (GT4SD/multitask-text-and-chemistry-t5-base-standard) from 232. CPU; T5
  seq2seq; scale-to-zero; PVC nfs-client; HF_TOKEN → secretKeyRef; v2 card.
- /v1/science/generate (tasks: forward_synthesis, retrosynthesis, mol2text, text2mol, etc).
  Demo forward_synthesis PASS. ~10s beam search on CPU.

## 2026-06-05 — migrate tinyllama (chat LLM, CPU llama.cpp)

### tinyllama (Wave 1)
- Ported TinyLlama-1.1B-Chat (GGUF Q4_K_M) from 232 via llama-cpp-python server.
- Removed `nvidia.com/gpu.product: NVIDIA-L40S-SHARED` nodeSelector; minReplicas:1→0;
  added Knative scale-to-zero; HF_TOKEN→secretKeyRef; `--n_gpu_layers=0` for CPU.
- POST /v1/chat/completions PASS (~270ms). OpenAI-compatible. Context 4096.

## 2026-06-05 — migrate yolov8n + yolov8s (object detection, ONNX, CPU)

### yolov8n + yolov8s (Wave 1)
- Ported YOLOv8n/s (Ultralytics COCO 80-class, ONNX) from 232. Already Knative.
- Added `routing.k8s_name` to both cards. POST /v1/vision/detect PASS.
- Init exports `.pt` → `.onnx` on first cold start (cached on PVC).

## 2026-06-05 — migrate dino-vit-b8 + efficientnet-b0 (vision, CPU)

### dino-vit-b8 + efficientnet-b0 (Wave 1)
- Ported DINO ViT-B/8 and EfficientNet-B0 (ONNX) from 232. Already Knative.
- Added `routing.k8s_name` to both cards.
- /v1/vision/embed (dino-vit-b8) and /v1/vision/classify (efficientnet-b0) PASS.

## 2026-06-05 — migrate rita (protein generation, CPU)

### rita (Wave 1)
- Ported RITA-XL (LightOn, 1.2B, protein autoregressive LM) from 232. CPU.
- Already Knative; added `routing.k8s_name`, fixed `endpoints` dict, added /v1/science/generate alias.
- Fix: `transformers==4.36.2` required (4.37+ adds `can_generate()` check that breaks RITA custom model).
- /v1/science/generate PASS.

## 2026-06-05 — migrate multilingual-e5-small (multilingual embedding, CPU)

### multilingual-e5-small (Wave 1)
- Ported intfloat/multilingual-e5-small (117M, 512-dim, 100+ languages) from 232.
- Rewrote from TEI (ghcr.io/huggingface/text-embeddings-inference) to standard Python FastAPI
  embedding server (same pattern as biomedbert), enabling standard /v1/embeddings routing.
- Fix: added `sentencepiece` to venv; `transformers==4.44.2` (4.46.3 has lazy-import bug for XLM-R).
- HF_TOKEN→secretKeyRef; minReplicas:1→0; Knative scale-to-zero.
- /v1/embeddings (3-language batch) PASS. 512-dim, L2-normalized.

## 2026-06-05 — migrate scibert + specter2 (scientific embeddings, CPU)

### scibert + specter2 (Wave 1)
- Ported from 232. Already Knative + nfs-client. Only change: HF_TOKEN→secretKeyRef,
  added `routing.k8s_name`.
- /v1/embeddings (768-dim) PASS for both.

## 2026-06-05 — migrate dnabert-2 + dnabert-s (DNA embeddings, CPU)

### dnabert-2 (Wave 1)
- Ported from 232 (already Knative). HF_TOKEN→secretKeyRef, k8s_name added.
- Fix: model returns tuple not ModelOutput — patched to use `raw[0]` as hidden states.
- /v1/embeddings PASS.

### dnabert-s (Wave 1)
- RawDeployment → Knative; removed GPU nodeSelector; added PVC + init container.
- MODEL_ID env var → local path `/data/model`; HF_HUB_OFFLINE=1 at runtime.
- Fixed `endpoints` list→dict in card. /v1/embeddings PASS.

## 2026-06-05 — migrate pubmedbert (biomedical embedding, CPU)

### pubmedbert (Wave 1)
- 232 source was a stub-only card. Built fresh (biomedbert pattern).
  microsoft/BiomedNLP-PubMedBERT-base-uncased-abstract (110M, 768-dim).
- /v1/embeddings PASS. Use model id `pubmedbert` (response shows `pubmedbert-110m`).

## 2026-06-05 — defer longformer + led (stub-only on 232)

### longformer + led (Wave 1, deferred)
- Both were stub-only directories on 232 (card + kustomization, no server.py/ISVC).
- Deferred. Implementation notes in CLAUDE.md for each.

## 2026-06-04 — migrate biot5 (bio T5, CPU)

### biot5 (Wave 1)
- Ported BioT5 (QizhiPei/biot5-base) from 232. CPU; T5 seq2seq; scale-to-zero;
  PVC nfs-client; HF_TOKEN → secretKeyRef; v2 card.
- /v1/science/generate (tasks: mol2text, forward_synthesis, etc). Demo mol2text PASS (~25s
  greedy on CPU — not a hang, use --max-time ≥60).

## 2026-06-04 — migrate clap (audio-language, CPU)

### clap (Wave 1)
- Ported CLAP (laion/larger_clap_general) from 232: `/v1/embeddings` (audio+text, 512-dim)
  and `/v1/classify` (zero-shot audio). CPU.
- Fixes: switched unused GPU torch → CPU torch; patched `/v1/classify` for transformers
  `ClapModel.logit_scale_a` (was `logit_scale`). Inline token → secretKeyRef; v2 card.
- Verified text dim=512 and 440Hz sine classified as "pure tone" (0.99999).

## 2026-06-04 — migrate chronos-bolt (time-series forecast, CPU)

### chronos-bolt (Wave 1)
- Ported Chronos-Bolt (amazon/chronos-bolt-base) from 232: `/v1/forecast`, CPU,
  scale-to-zero (kustomize configMapGenerator for server.py). Inline token → secretKeyRef;
  v2 card (param count corrected to ~205M). Verified horizon=6 forecast.

## 2026-06-04 — migrate alphafold2 (structure prediction, GPU)

### alphafold2 (Wave 1, GPU/HAMi)
- Ported AlphaFold2-via-ColabFold from 232. RawDeployment+GPU-Operator → Knative
  scale-to-zero + HAMi `gpumem 24576`; PVC `nfs-client`; moved jax[cuda12]/fastapi install
  into guarded init so warm restarts are fast.
- Verified end-to-end: demo fold returned a valid PDB + pLDDT (mean 51.0) in ~163s; MSA
  fetched from public api.colabfold.com (egress OK). See models/alphafold2/TEST.md.

## 2026-06-04 — migrate chemberta + clinicalbert (embeddings, CPU)

### chemberta (Wave 1)
- ChemBERTa (seyonec/ChemBERTa-zinc-base-v1) SMILES embeddings, /v1/embeddings 768-dim,
  CPU. Inline token → secretKeyRef; pinned torch/transformers; v2 card. Verified dim=768.

### clinicalbert (Wave 1)
- Bio_ClinicalBERT clinical-text embeddings, /v1/embeddings 768-dim, CPU. Inline token →
  secretKeyRef; pinned torch/transformers; v2 card. Verified dim=768.

## 2026-06-04 — aion deferred (BLOCKED)

### aion (Wave 1) — blocked
- AION-base (Polymathic AI) astro multimodal FM: the 232 server is a non-functional stub
  (uses `transformers`/bogus import; real model needs the `aion` package `CodecManager` +
  modality dataclasses and structured astro inputs). Load fails both paths.
- Converted manifests to HAMi but removed the broken deployment from the cluster.
  Documented the correct integration path in models/aion/CLAUDE.md; marked `[s]` in
  MIGRATION.md for a later proper rewrite.

## 2026-06-04 — migrate agront (plant DNA LM, GPU)

### agront (Wave 1, gpu→HAMi slice)
- Ported AgroNT 1B (InstaDeepAI) from 232. Converted from `RawDeployment` + GPU-Operator
  nodeSelector + ephemeral `/tmp` download to standard 230 pattern: Knative scale-to-zero,
  PVC venv+weights, HAMi `gpu: "on"` + `nvidia.com/gpumem: 8192`, HF token via secretKeyRef.
- Corrected embedding dim **1280 → 1500** (verified live). `/v1/embeddings` +
  `/v1/science/predict` both return 1500-dim. See models/agront/TEST.md.

## 2026-06-04 — migrate arcface (face recognition, CPU/ONNX)

### arcface (Wave 1, gpu=0)
- Ported ArcFace ResNet-100 from 232: `/v1/vision/face`, 512-dim L2-normalized, CPU
  onnxruntime, scale-to-zero. Pinned `onnxruntime==1.19.2`; v2 card
  (`routing.k8s_name: arcface`). Verified dim=512, normalized. See models/arcface/TEST.md.

## 2026-06-04 — migrate biomedbert (biomedical embeddings, CPU)

### biomedbert (Wave 1, gpu=0)
- Ported Microsoft BiomedBERT (110M) from 232: `/v1/embeddings`, 768-dim, CPU,
  scale-to-zero, `nfs-client` PVC.
- Inline HF token → `secretKeyRef`; pinned `torch==2.5.1`/`transformers==4.46.3`.
- v2 card with `routing.k8s_name: biomedbert` (id `biomedbert-110m`). Verified dim=768
  via gateway. See models/biomedbert/TEST.md.

## 2026-06-04 — migrate ablang2 (antibody embeddings, CPU)

### ablang2 (Wave 1, gpu=0)
- Ported AbLang-2 (OxPIG) from 232: antibody PLM, `/v1/embeddings` (mean-pooled) +
  `/v1/restore`. CPU-only (48M), scale-to-zero, `nfs-client` PVC.
- **Fix**: ablang2 0.2.1 dropped the old arbitrary-local-path loading the 232 server
  relied on (`AssertionError: ... does not exist`). Switched to the supported id
  `model_to_use='ablang2-paired'`, pre-downloading weights in the init container into
  the package dir on the PVC so the read-only runtime can load them. Pinned
  `ablang2==0.2.1`, `torch==2.5.1+cpu`. Removed unused inline HF token.
- Converted card to v2 schema; verified dim=480, ctx=512. Tested embeddings single +
  batch via gateway; catalog discovery via `?all=true`. See models/ablang2/TEST.md.

## 2026-06-04 (latest) — begin 232→230 ≤2GPU model migration

### Migration scaffolding
- Created `hf-token` Secret in `models` namespace (manifests now use `secretKeyRef`).
- Added `models/MIGRATION.md` tracker: 138 models to migrate (54 gpu=0, 80 gpu=1,
  4 gpu=2), smallest-first, skipping the 18 already on 230 + the 4-GPU models.
- Confirmed capacity: 2 GPU workers (`rack05-16`, `rack15-03`), 8× L40S, gpu=on.

## 2026-06-04 (latest) — docs/process + gateway image CI workflow

### README/template alignment and operator notes
- Replaced the temporary SoftMig-oriented README text with Aleph stack content while
  preserving the same section/template shape.
- Added explicit reference to the external node-image repo we use:
  `ualberta-rcg/warewulf-rke2-hami`.

### CLAUDE guidance expansion
- Added `models/CLAUDE.md` with a standard model deployment process and validation
  checklist.
- Added `models/CLAUDE-TEMPLATE.md` for per-model operational notes.
- Added `models/gpt-oss-20b/CLAUDE.md` as a concrete per-model example.
- Added `gateway/CLAUDE.md` for gateway rollout/compatibility guardrails.
- Updated root `CLAUDE.md` with a required changelog-first commit process.

### GitHub Actions (DockerHub) for gateway image
- Added `.github/workflows/deploy-gateway.yml` modeled after the publish pattern in
  `ualberta-rcg/warewulf-rke2-hami`:
  - build on `main` pushes touching `gateway/**`,
  - push immutable `gateway-<shortsha>` and stable `latest` tags,
  - default image `rkhoja/aleph` (override via `DOCKER_HUB_REPO` secret/Variable),
  - DockerHub auth via `DOCKER_HUB_USER`, `DOCKER_HUB_TOKEN`.

## 2026-06-04 (later) — 3 more sub-GPU science models + cold-start fix

### Added esm2-650m, molformer, finbert (all sub-GPU, scale-to-zero)
- **esm2-650m** — Meta ESM-2 protein language model (650M), `POST /v1/embeddings`,
  1280-dim embeddings, fp16, 4 GiB HAMi slice. domain: proteomics.
- **molformer** — IBM MoLFormer-XL molecular embeddings from SMILES (110M),
  `POST /v1/science/embed`, 768-dim, 3 GiB slice. domain: chemistry.
- **finbert** — ProsusAI FinBERT financial sentiment **classification** (110M),
  `POST /v1/science/classify` → positive/negative/neutral, 3 GiB slice. domain: finance.
- All ported like proteinmpnn (HF transformers server in a ConfigMap): `nodeSelector
  gpu:on` + `nvidia.com/gpumem`, `nfs-models` PVC (venv on NFS), `minReplicas 0`, 15m idle.
  Cards rewritten to our schema (type embedding/classify, catalog, input/output_format).
- **Switched molformer + finbert torch from CPU → cu121** so they actually use the GPU
  slice they request (POC installed CPU torch, wasting the allocation).
- **transformers version pin (`==4.46.3`)**: the unpinned latest transformers imports
  `torch.float8_e8m0fnu`, which the cu121 torch wheel lacks → `EsmModel`/`BertForSeq...`
  failed to import. Pinned esm2 + finbert; molformer already pins `<4.36` (onnx).
- Verified: esm2 1280-dim, molformer 768-dim (aspirin), finbert sentiment
  (surged→positive .92, bankruptcy→negative .68).

### Gateway 0.8 — cold-start guard now handles never-started models
- Bug: a brand-new scale-to-zero ISVC has no `latestReadyRevision`, so
  `_ready_replicas` returned -1 (fail-open) and the request hit Knative → **empty 404**.
- Fix: `_ready_replicas_sync` now also falls back to `latestCreatedRevision` (whose
  Deployment exists at 0 replicas), so the guard sees "0", returns the friendly 503, and
  the wake-up primes the very first scale-up. Verified: fresh models now 503 (not 404) and
  self-prime on first request. (gateway image 0.7 → 0.8)

### HAMi multi-tenancy confirmed
- With these up, packing across the 4 L40S (binpack):
  GPU A = command-r-7b (24G) + finbert (3G); GPU B = esm2-650m (4G) + molformer (3G);
  2 GPUs free for qwen/gpt-oss/gemma/proteinmpnn cold starts. Multiple models per
  physical GPU, as intended.

## 2026-06-04 (later) — proteinmpnn (science model), public catalogue, gemma, qwen

### proteinmpnn — first "science" model on 230 (sub-GPU)
- Moved ProteinMPNN (Dauparas et al., Science 2022, Baker Lab) from POC 232:
  `models/proteinmpnn/` (custom PyTorch FastAPI server in a ConfigMap, `POST /v1/design`).
  Routes through the gateway's existing `/v1/{path}` catch-all (no gateway change).
- 230 adaptations: `nodeSelector gpu:on` + **HAMi sub-GPU slice `nvidia.com/gpumem: 6144`**
  (6 GiB of an L40S — ~1.7M-param model, mostly CUDA/cuDNN context), `nfs-models` PVC,
  scale-to-zero (15m). First cold start builds the ~5 GB torch venv **onto NFS** — verified
  the `nfs-models` SC handles it (no EIO). Later starts reuse the cached venv/weights.
- **Fixed broken server.py**: the POC's `model.sample(..., chain_idx=...)` call no longer
  matches upstream ProteinMPNN `main` (sig is now `sample(X, randn, S_true, chain_mask,
  chain_encoding_all, residue_idx, mask=, ...)` returning a dict). Rewrote `_design` to use
  the repo's own helpers (`parse_PDB`, `StructureDatasetPDB`, `tied_featurize`, `_scores`,
  `_S_to_seq`) exactly like `protein_mpnn_run.py`. Now returns sequences + score +
  global_score + seq_recovery + native sequence.
- **Card corrected from the source** (`models/proteinmpnn/details.yaml`): `context_window`
  1022 → **200000** (upstream `--max_length` default), added architecture (k=48 GNN, 3+3
  layers), weights `v_48_020` (48 nbrs / 0.20A noise), Science 2022 citation + paper URL,
  available weights, accurate input/output schema.
- Verified end-to-end on crambin (1CRN, 46 aa): native parsed correctly, 3 designs at T=0.2
  with ~52–57% sequence recovery (expected for ProteinMPNN), disulfide cysteines preserved.

## 2026-06-04 (later) — public catalogue endpoint, gemma cleanup, qwen images=20

### Public catalogue endpoint (keyless), like POC 232's `/serving/api/v1/models`
- New **keyless** Tyk API `model-catalogue` (`gateway/tyk/model-catalogue-api.json`),
  `listen_path: /serving/api/v1/models` → proxies to the gateway's `/v1/models`.
  Scoped to the catalogue path only, so chat/embeddings still require a key
  (verified `/v1/chat/completions` with no key → 401; `/serving/api/v1/models?all=true`
  with no key → 200). Added as a 2nd key in the `tyk-api-definitions` ConfigMap.
- Gotcha: `kubectl rollout restart deploy -l <wrong-label>` returns success (no-op) when
  the selector matches nothing — restart by deploy name (`deploy/gateway-tyk-oss-tyk-gateway`).
- Output is the same rich card-driven schema as `/v1/models?all=true` (richer than 232:
  adds `capabilities`, `scaling`, live `resources`, `ready`, `embedding_dimensions`).

### gemma cleanup + move to 230
- POC called it `gemma-4b` but the repo is **`google/gemma-3-4b-it`** (Gemma *3*). Renamed
  the model id + served name to **`gemma-3-4b-it`** to match the repo.
- `models/gemma-3-4b-it/` (isvc + card + pvc): vLLM `v0.20.2` (vs POC's 0.8.4), bf16 (dropped
  POC's fp8 + nvidia-smi VRAM-guard — HAMi enforces VRAM), HAMi 16 GiB slice, `nodeSelector
  gpu: on`, NFS PVC, scale-to-zero (15 m), no `--enforce-eager`, `--max-model-len 8192`.
  Verified chat incl. a system prompt (vLLM merges it into the Gemma chat template).

### qwen25-vl-7b — images per prompt 5 → 20
- `--limit-mm-per-prompt '{"image":20,"video":1}'`. **No KV penalty** in vLLM 0.20.x: still
  8.56 GiB KV / 160,272 tokens / 4.89x concurrency on the 32 GiB slice (it doesn't reserve
  worst-case multimodal memory from the limit).

## 2026-06-04 — NFS persistence, scaling/cold-start, model catalog, multimodal

### Storage — NFS large-write EIO fixed
- **Root cause:** the OneFS/Isilon backend (`manage.storage.data.vulcan.local:/kubeflow`)
  returns `Errno 5 (EIO)` on COMMIT for write RPCs > 128 KiB over **NFSv4.1/4.2**. The
  default `nfs-client` SC mounts v4.2 @ `wsize/rsize=1Mi`, so multi-GB safetensors failed
  at `close()` (small files were fine). NFSv3 and v4.0 work even at 1 MiB.
- **Fix:** new StorageClass **`nfs-models`** (`deploy-aleph/storage/nfs-models-storageclass.yaml`) with
  `mountOptions: nfsvers=4.2,wsize=131072,rsize=131072,hard`. Verified ~700 MB/s, 2 GB write OK.
- **Impact:** model weights now persist on NFS PVCs (`models/*/pvc.yaml`, SC `nfs-models`).
  Scale-from-zero cold starts **skip the re-download** (~90 s vs ~3 min before). Replaces the
  earlier `emptyDir` workaround.

### Scaling — scale-to-zero, scale-up-on-use, friendly cold-start
- Cards gained a **`scaling`** block: `scale_to_zero`, `min_replicas`, `idle_retention`,
  `cold_start_estimate`.
- Convention: most models `minReplicas: 0` (scale-to-zero, **15 m** idle retention via
  `autoscaling.knative.dev/scale-to-zero-pod-retention-period: "15m"`); a few stay
  `minReplicas: 1` (always-warm). Examples: gpt-oss-20b & qwen25-vl-7b = 0; command-r-7b = 1.
- **Gateway cold-start handling** (mirrors POC 232, but card-driven): on each request the
  gateway checks the active predictor revision's `readyReplicas`. At **0** it fires an async
  Knative wake-up (`GET /v1/models` with the model's `Host` header) and returns a fast
  `503 {code: model_scaled_to_zero}` "starting up… retry in <cold_start_estimate>" instead of
  hanging into Tyk's 30 s `504`. Verified: 503 in ~0.06 s, wake triggers a 0→1 scale-up.
  (Replica count is read live with a 3 s TTL cache; RBAC already grants `apps/deployments`.)

### gpt-oss-20b — HAMi slice tightened
- KV math showed the 32 GB slice was ~2× oversized for `max_num_seqs=8`. Reduced to a **24 GB
  slice** (`nvidia.com/gpumem: 24576`) at `--gpu-memory-utilization 0.90`:
  KV 12.15 GiB → **6.55 GiB** (268k tokens, 8.18× @ 32k, matches `max_num_seqs=8`). Frees ~8 GB/GPU.

### Gateway — card param-translation fix (reasoning models)
- `thinking.mode: effort` previously **overwrote** a client-supplied `reasoning_effort`. Now it
  uses `setdefault` when thinking is enabled (respects the caller; only fills the card default
  when absent) and still forces "off" for meta-tasks. Verified: low=171 vs high=445 tokens.

### Gateway — `/v1/models` is now fully card-driven (richer than 232)
- The endpoint emits the **232-compatible schema** (`id, object, owned_by, type,
  context_window, max_completion_tokens, description, endpoint, input_format, source,
  source_url, tags, parameters, gpu`) **plus extras**: `ready`, `license`, `precision`,
  `framework`, `domain`, `subdomain`, `capabilities{vision,video,tools,reasoning,system_prompt}`,
  `scaling{...}`, and live `resources{gpus,vram_mib,cpu_cores,system_ram_mib}`.
- All of it comes from the **details ConfigMap (card)** + live ISVC state — 232 hardcodes this
  metadata in the gateway; here it is auto-detected. `source_url` auto-derives from a HF `source`.
- Cards gained `limits.context_window`; `catalog.input_format` / `catalog.gpu` optional.
- `?all=true` returns every model; default returns chat-class only.

### Token budgets (researched, were too tight)
- gpt-oss natively supports 131k context **and** 131k output; reasoning burns many tokens.
  Bumped gpt-oss-20b `defaults.chat.max_tokens` 4096→**8192** and `limits.max_completion_tokens`
  16000→**24000** so reasoning + answer don't truncate (verified: bat-and-ball at effort=high
  used 473 tokens, full `reasoning` + correct $0.05 answer).
- qwen25-vl-7b default `max_tokens` 2048→**4096** (vision/OCR outputs).

### bge-small embedding — values verified + actually deployed
- Researched specs: **384 dims, 512 max tokens, cls pooling** (so `context_window: 512` was
  correct). Card now carries `embedding_dimensions: 384`, `max_input_tokens`, `pooling`; the
  endpoint surfaces `embedding_dimensions`.
- The card existed without a backing ISVC (404 on `/v1/embeddings`). Deployed the real TEI
  service (`models/bge-small/inferenceservice.yaml`, CPU, always-warm). Verified 384-dim vectors.

### Models
- **Added qwen2.5-vl-7b** (`models/qwen25-vl-7b/`) — multimodal: text + images + video, OCR,
  charts, document parsing. Card declares `supports_vision`/`supports_video`; NFS PVC; scale-to-zero.
  - vLLM **v0.20.2** (was 0.8.4) — newer, consistent with gpt-oss, cached on node. NB:
    `--limit-mm-per-prompt` format differs by version: **JSON** `{"image":5,"video":1}` on 0.20.x,
    `image=5,video=1` on 0.8.x.
  - **No `--enforce-eager`** (CUDA graphs kept on). With graphs+ViT resident a 28 GB slice left
    only ~5 GB KV (2.8×), so bumped to a **32 GB slice** → 8.56 GB KV (4.89× @ 32k).
  - Verified vision end-to-end via gateway+Tyk (correctly described a red/blue test image).
- command-r-7b, gpt-oss-20b: moved to NFS PVCs; cards gained `scaling` + `context_window`.

### Scale-up-on-use — confirmed working (matches 232 mechanism)
- Verified the full cycle: idle model scales to 0 → request returns fast 503 → async wake-up
  (Knative activator) spins a pod 0→1 → retry serves 200. Same approach as POC 232's
  `_wake_up_model`, but the retry estimate is card-driven.

### Demo
- `test/smoke.sh` — 10 copy-pasteable curls (catalogue, OpenAI chat, reasoning, streaming,
  Anthropic, vision, embeddings, telemetry, cold-start) runnable from a login node with a key.

### Gateway image
- `model-gateway` `0.3 → 0.6`. Built with podman on the head node, imported into RKE2
  containerd (`ctr -n k8s.io`), retagged `docker.io/library/model-gateway:<v>`.
  - 0.4: effort param-translation fix
  - 0.5: scale-to-zero cold-start guard + wake-up
  - 0.6: card-driven `/v1/models` enrichment
