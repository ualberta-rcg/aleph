# Gemma 4 26B A4B — Operational Notes

## Identity
- **Model**: `google/gemma-4-26B-A4B-it` (25.2B total / 3.8B active sparse MoE, 128 experts, 8 routed + 1 shared; hybrid sliding-window `head_dim=256` + global `head_dim=512` attention; vocab 262,144; multimodal text+image; Apache-2.0)
- **Type**: Chat (`mode: "api"`, reasoning + vision + native tool calling)
- **Framework**: `vllm/vllm-openai:v0.34.0@sha256:20fdb089454afbb324efa4110a2c025ff7b27cc1a086e07aa580b18df8ad1ce1`, TP=1
- **Source**: https://huggingface.co/google/gemma-4-26B-A4B-it

## Current vLLM Config (Hardened 2026-12-11)
```
vllm serve /data/model
  --served-model-name gemma-4-26b-a4b
  --port 8080
  --tensor-parallel-size 1
  --max-model-len 131072
  --quantization fp8
  --kv-cache-dtype fp8
  --gpu-memory-utilization 0.88
  --trust-remote-code
  --enable-prefix-caching
  --enable-auto-tool-choice
  --tool-call-parser gemma4
  --reasoning-parser gemma4
  --limit-mm-per-prompt '{"image": 16}'
  --max-num-seqs 8
  --max-num-batched-tokens 4096
```
Env: `HF_HUB_OFFLINE=1`, `HF_HUB_CACHE=/tmp/hf-cache`, `VLLM_WORKER_MULTIPROC_METHOD=spawn`, `OMP_NUM_THREADS=1`, `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`.

*(Note: vLLM `v0.34.0` logs a benign deprecation notice suggesting `--quantization fp8_per_tensor` instead of `fp8` for online quantization; `fp8` works cleanly and maps to `Fp8PerTensorOnlineLinearMethod`.)*

## Measured Startup Metrics (2026-12-11, vLLM v0.34.0 on 1× L40S)
- **Init container**: skips venv + weight download in seconds when PVC `gemma-4-26b-a4b-data` already holds `/data/model` (~48.1 GiB across 2 safetensors shards).
- **Backends**: `TRITON_ATTN` (auto-selected on SM89 for heterogeneous 256/512 head dims — cleanly avoids the B300/SM10.3 TRTLLM-GEN `v0.34.0` issue `#68523`), `CutlassFP8ScaledMMLinearKernel`, `TRITON` Fp8 MoE, `FlashInfer` top-p/top-k sampling.
- **Model loading**: `25.65 GiB` GPU memory in `67.5 s` (NFS4 read; online FP8 quantization `1.13 s`; multimodal warmup `37.8 s`).
- **KV cache & headroom**: `Available KV cache memory: 12.48 GiB` → **`702,048` tokens (`5.36×` concurrency at `131,072` ctx)**, `enable_prefix_caching=True`, ~`5.3 GiB` free VRAM headroom per 48 GB L40S.
- **Engine init**: `80.25 s` (`torch.compile`: `39.66 s`; CUDA graphs: `2 s`, `0.02 GiB`).

## Resources & Scaling
- **GPU**: 1× L40S whole device (`nvidia.com/gpu: "1"` in both `requests` and `limits`, NO `nvidia.com/gpumem`).
- **CPU / RAM / SHM**: `4/8` CPU, `32Gi/48Gi` RAM, `8Gi` memory-backed `/dev/shm`.
- **Scaling**: Always-on (`minReplicas: 1`, `maxReplicas: 4`, `scaleTarget: 8`, `timeout: 300`).
- **Probes**: `livenessProbe` tightened to `15s × 2` (`initialDelaySeconds: 120`); `readinessProbe` `10s × 3`; `startupProbe` `30s × 40`.

## Operational History & Lessons Learned
- **2026-06-18**: Standardized v2 card (`mode: toggle` — Gemma 4 activates thinking via `chat_template_kwargs.enable_thinking`, not raw `reasoning_effort`) and image-native vLLM serving with idempotent venv-on-PVC download initContainer.
- **2026-12-11 (`prompt_logprobs` CUDA OOM fix → vLLM `v0.34.0` upgrade)**:
  - **Root cause on `v0.20.2`**: `/v1/completions` `prompt_logprobs` (`echo=true, logprobs=1`) against Gemma 4's 262,144-token vocab hit unchunked fp32 `logits.log_softmax` (`_get_prompt_logprobs_dict` → `compute_logprobs`), spiking 1.03 GiB+ when `--gpu-memory-utilization=0.92` left only 1.13 GiB free (776 MiB fragmented) and killing `EngineCore` (`EngineDeadError`).
  - **Fix**: Clean delete + recreate of `isvc/gemma-4-26b-a4b` (PVC `gemma-4-26b-a4b-data` preserved) on digest-pinned `vllm/vllm-openai:v0.34.0` with `--gpu-memory-utilization 0.88`, `--kv-cache-dtype fp8`, `--enable-prefix-caching`, `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`, `HF_HUB_OFFLINE=1`, `OMP_NUM_THREADS=1`, and tightened `livenessProbe` (`15s × 2`).
  - **Validation (2026-12-11)**: Authenticated edge `test.py` **34 PASS / 2 EXP / 0 FAIL / 0 SKIP of 36** (vision single + multi-image, tools + multi-turn continuation, thinking ON/OFF/budget/stream with answer assertions, meta-tasks, Anthropic `/v1/messages` + `count_tokens` parity, `/v1/completions` `prompt_logprobs` smoke `200` in `0.1s`, guardrails); 0 OOMs, 0 restarts.

## Files
- `pvc.yaml` — 60 GiB RWX `nfs-models` PVC (`gemma-4-26b-a4b-data`)
- `inferenceservice.yaml` — KServe ISVC (`vllm v0.34.0`, TP1 whole GPU, always-on `min1/max4`)
- `details.yaml` — v2 gateway card ConfigMap (`mode: "api"`)
- `test.py` — 36-check authenticated public-edge vision + reasoning battery
- `README.md` — deploy & usage guide
- `CLAUDE.md` — this file
