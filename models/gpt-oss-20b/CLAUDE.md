# gpt-oss-20b — Operational Notes

## Identity
- **Model**: `openai/gpt-oss-20b` (21B total / 3.6B active sparse MoE, 32 experts, MXFP4; interleaved full + sliding-window 128 attention with attention sinks; vocab 201,088; Apache-2.0)
- **Type**: Chat (`mode: "api"`, effort reasoning + harmony tool calling, text-only)
- **Framework**: `vllm/vllm-openai:v0.34.0@sha256:20fdb089454afbb324efa4110a2c025ff7b27cc1a086e07aa580b18df8ad1ce1`, TP=1
- **Source**: https://huggingface.co/openai/gpt-oss-20b

## Current vLLM Config (Hardened 2026-12-11)
```
vllm serve /data
  --served-model-name gpt-oss-20b
  --port 8080
  --tensor-parallel-size 1
  --max-model-len 131072
  --kv-cache-dtype fp8
  --gpu-memory-utilization 0.85
  --max-num-seqs 8
  --max-num-batched-tokens 8192
  --enable-prefix-caching
  --reasoning-parser openai_gptoss
  --tool-call-parser openai
  --enable-auto-tool-choice
```
Env: `HF_HUB_OFFLINE=1`, `HF_HUB_CACHE=/tmp/hf-cache`, `VLLM_WORKER_MULTIPROC_METHOD=spawn`, `OMP_NUM_THREADS=1`, `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`.
*(Dropped legacy `VLLM_ATTENTION_BACKEND=TRITON_ATTN_VLLM_V1`; `v0.34.0` auto-selects `TRITON_ATTN` on SM89 cleanly. Note: weights live directly at `/data` on PVC `gpt-oss-20b`, NOT `/data/model`.)*

## Measured Startup Metrics (2026-12-11, vLLM v0.34.0 on 24 GiB L40S HAMi slice)
- **Backends**: `TRITON_ATTN` + `MARLIN` Mxfp4 MoE on SM89.
- **Model loading**: `13.7 GiB` memory in `13.8 s` (init skipped download).
- **KV cache & headroom**: `Available KV cache memory: 5.47 GiB` → **`410,885` tokens (`3.13×` concurrency at `131,072` ctx, +46% KV vs `v0.20.2` @ `0.90`)**, leaving ~`3.6 GiB` free headroom on the 24 GiB slice (vs ~480 MiB before).
- **Engine init**: `32.26 s` (`torch.compile`: `13.07 s`; CUDA graphs: `6 s`, `0.14 GiB`).

## Resources & Scaling
- **GPU**: 1× L40S HAMi slice (`nvidia.com/gpu: "1"`, `nvidia.com/gpumem: "24576"` in both `requests` and `limits`).
- **CPU / RAM / SHM**: `4/8` CPU, `16Gi/32Gi` RAM, `8Gi` memory-backed `/dev/shm`.
- **Scaling**: Always-on (`minReplicas: 1`, `maxReplicas: 4`, `scaleTarget: 8`, `timeout: 600`).
- **Probes**: `livenessProbe` tightened to `15s × 2` (`initialDelaySeconds: 120`); `readinessProbe` `10s × 3`; `startupProbe` `15s × 40`.

## Operational History & Lessons Learned
- **2026-06-18**: Standardized v2 card (`mode: effort`, harmony tools, managed-thinking stripping on OFF).
- **2026-12-11 (`prompt_logprobs` CUDA OOM fix → vLLM `v0.34.0` upgrade)**:
  - **Root cause on `v0.20.2`**: `/v1/completions` `prompt_logprobs` (`echo=true, logprobs=1`) against the 201,088-token vocab hit unchunked fp32 `logits.log_softmax` (`_get_prompt_logprobs_dict` → `sampler.py:292`), spiking 1.54 GiB+ with only 480 MiB free at `--gpu-memory-utilization=0.90` on the 24 GiB slice and killing `EngineCore` (`EngineDeadError`).
  - **Fix**: Clean delete + recreate of `isvc/gpt-oss-20b` (PVC `gpt-oss-20b` preserved) on digest-pinned `vllm/vllm-openai:v0.34.0` with `--gpu-memory-utilization 0.85`, `--kv-cache-dtype fp8`, `--max-num-batched-tokens 8192`, `--enable-prefix-caching`, `HF_HUB_OFFLINE=1`, `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`, matching GPU/gpumem `requests`, and tightened `livenessProbe` (`15s × 2`).
  - **Validation (2026-12-11)**: Authenticated edge `test.py` **32 PASS / 3 EXP / 0 FAIL / 0 SKIP of 35**; +46% KV pool (`410.9k` vs `281.3k` tokens), 0 OOMs, 0 restarts.

## Notes
- gpt-oss always reasons internally — "off" sends `low` effort, strips reasoning, and caps `max_tokens` to `2048`.
- `defaults.meta_tasks` uses `384` tokens (higher than toggle models because gpt-oss spends small internal reasoning tokens before the short meta answer).
- High effort is token-voracious: give adequate `max_tokens` or the answer comes back empty.

## Files
- `pvc.yaml` — 40 GiB RWX `nfs-models` PVC (`gpt-oss-20b`)
- `inferenceservice.yaml` — KServe ISVC (`vllm v0.34.0`, TP1 24 GiB slice, always-on `min1/max4`)
- `details.yaml` — v2 gateway card ConfigMap (`mode: "api"`)
- `test.py` — 35-check authenticated public-edge battery
- `README.md` — deploy & usage guide
- `CLAUDE.md` — this file
