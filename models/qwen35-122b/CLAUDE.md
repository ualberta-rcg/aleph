# Qwen3.5-122B Operational Notes

## Identity
- **Model**: `Qwen/Qwen3.5-122B-A10B-FP8` (122B total / 10B active, sparse MoE — 256 experts, 8 routed + 1 shared; hybrid 75% Gated DeltaNet + 25% Gated Attention; vocab 248,320; Apache-2.0)
- **Type**: Chat (`mode: "api"`, reasoning + native tool calling, language-model-only)
- **Framework**: `vllm/vllm-openai:v0.32.0@sha256:befccf0e7e4089aa23926bb6f887a85c0d46c2a99e6de5c5ffdf5cb7957c5b34`, TP=4
- **Source**: https://huggingface.co/Qwen/Qwen3.5-122B-A10B-FP8

## Current vLLM Config (Hardened 2026-12-10)
```
vllm serve /data/model
  --served-model-name=qwen35-122b
  --tensor-parallel-size=4
  --max-model-len=131072
  --dtype=auto
  --kv-cache-dtype=fp8
  --gpu-memory-utilization=0.88
  --max-num-seqs=16
  --max-num-batched-tokens=8192
  --enable-prefix-caching
  --reasoning-parser=qwen3
  --enable-auto-tool-choice
  --tool-call-parser=qwen3_coder
  --language-model-only
  --disable-custom-all-reduce
  --port=8080
```
Env: `HF_HUB_OFFLINE=1`, `HF_HUB_CACHE=/tmp/hf-cache`, `VLLM_WORKER_MULTIPROC_METHOD=spawn`, `OMP_NUM_THREADS=1`, `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`.
*(Dropped legacy `VLLM_ATTENTION_BACKEND=TRITON_ATTN_VLLM_V1`, which was ignored even on `v0.20.2`; `v0.32.0` auto-selects FlashInfer on SM89 + Triton/FLA GDN prefill.)*

## Measured Startup Metrics (2026-12-10, vLLM v0.32.0 on 4× L40S)
- **Init container**: skips venv + weight download in seconds when PVC `qwen35-122b` already holds `/data/model` (~118.4 GiB across 39 safetensors shards).
- **Model loading**: `28.92 GiB` / GPU in `224 s` (NFS4 cold read; `MarlinFP8ScaledMMLinearKernel`, `TRITON` Fp8 MoE, `Triton/FLA GDN` prefill, `FLASHINFER` `fp8_e4m3fn` KV on `sm89`, V2 Model Runner).
- **KV cache & headroom**: `Available KV cache memory: 8.12 GiB` → **`1,284,125` tokens (`9.80×` concurrency at `131,072` ctx)**, hybrid Mamba/attention block alignment at `2096` tokens (`+0.58%` padding), `enable_prefix_caching=True`. ~`4.1 GiB` free headroom per 48 GB L40S (vs ~0.7–1.4 GiB previously).
- **Engine init**: `114.71 s` (`torch.compile`: `32.66 s`; CUDA graphs PIECEWISE+FULL: `12 s`, `0.24 GiB`). Total boot to Ready: ~6.5 min.

## Resources & Scaling
- **GPU**: 4× L40S (48 GB each), whole devices (`nvidia.com/gpu: "4"` in both `requests` and `limits`, NO `nvidia.com/gpumem`).
- **CPU / RAM / SHM**: `8/16` CPU, `64Gi/128Gi` RAM, `16Gi` memory-backed `/dev/shm`.
- **Scaling**: **Always-on (`minReplicas: 1`, `maxReplicas: 1`)**, `scaleTarget: 16`.
- **Probes**: `livenessProbe` tightened to `15s × 2` (`initialDelaySeconds: 180`); `readinessProbe` `15s × 3`; `startupProbe` `30s × 60`.

## Operational History & Lessons Learned
- **2026-06-27**: Standardized PVC (`qwen35-122b`, 150Gi RWX) and gemma-4 venv-on-PVC initContainer (`vllm serve /data/model`).
- **2026-10-27 (TP4 scaling ceiling)**: Capped `maxReplicas: 2 → 1`. When KPA requested a 2nd TP4 replica, no 4-GPU node was free, leaving a Pending pod whose HAMi reservation blocked 4 cards and refused fleet scale-from-zero wakes (`503 insufficient_capacity`). **Standing rule**: TP4 whole-card models stay capped at `maxReplicas: 1`.
- **2026-12-10 (`prompt_logprobs` CUDA OOM fix → vLLM `v0.32.0` upgrade)**:
  - **Root cause on `v0.20.2`**: `/v1/completions` `prompt_logprobs` (`echo=true, logprobs=1`) against Qwen3.5's 248,320-token vocab hit unchunked fp32 `logits.log_softmax` (`_get_prompt_logprobs_dict` → `compute_logprobs`), spiking 670–982 MiB+ when `--gpu-memory-utilization=0.95` left only 0.7–1.4 GiB free and killing `EngineCore` (`EngineDeadError`).
  - **Fix**: Clean delete + recreate of `isvc/qwen35-122b` (PVC preserved) on `vllm/vllm-openai:v0.32.0` (digest-pinned, fused `_topk_log_softmax_kernel` + in-budget CUDA graphs) with `--gpu-memory-utilization=0.88`, `--kv-cache-dtype=fp8`, `--max-num-batched-tokens=8192`, `--enable-prefix-caching`, `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`, and `livenessProbe` `15s × 2`.
  - **Validation (2026-12-10)**: Authenticated edge `test.py` **32 PASS / 3 EXP / 0 FAIL / 0 SKIP of 35**; +20% larger KV pool (`1.28M` vs `1.07M` tokens), 0 OOMs, 0 restarts.
  - **Do NOT use**: `nvfp4` KV cache (no SM89 backend) or `--calculate-kv-scales` (crashes worker).

## Thinking Mode & Gateway Meta-Tasks
- Gateway `param_translation.thinking` (`mode: "toggle"`): ON → `chat_template_kwargs.enable_thinking=true` (exposes `reasoning`), OFF → `enable_thinking=false` + `max_tokens` clamped to `2048`.
- `defaults.chat`: `temperature: 1.0`, `top_p: 0.95`, `top_k: 20` (official Qwen3.5 thinking defaults).
- For `reasoning_model: true`, `prepare_chat()` applies `defaults.chat.max_tokens` before `meta_tasks` and treats `meta_tasks.<task>.max_tokens` as a floor (`max(cur, cap)`), then clamps think-OFF to `off_max_tokens` (`2048`). `test.py`'s `_meta` passes `max_tokens=cap` without `reasoning_effort` to verify meta-task detection disables thinking (`rc_len=0`) and stays within budget.

## Files (6-file contract)
- `pvc.yaml` — 150 GiB RWX `nfs-models` PVC
- `inferenceservice.yaml` — KServe ISVC (`vllm v0.32.0`, TP4, always-on `min1/max1`)
- `details.yaml` — v2 gateway card ConfigMap (`mode: "api"`)
- `test.py` — 35-check public-edge battery (+ `RUN_STRESS=1` `s1`–`s7`)
- `README.md` — deploy & usage guide
- `CLAUDE.md` — this file
