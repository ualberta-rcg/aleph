# Qwen3.5-122B

Qwen3.5-122B-A10B-FP8 (`Qwen/Qwen3.5-122B-A10B-FP8`, Apache-2.0) — 122B total / 10B active sparse MoE (hybrid 75% Gated DeltaNet + 25% Gated Attention, 256 experts), deployed language-model-only (vision encoder disabled) with toggle thinking (`enable_thinking`) and native tool calling (`qwen3_coder`) at 131K context on 4× L40S.

## Serving Config

| Setting | Value |
|---|---|
| Engine | `vllm/vllm-openai:v0.32.0@sha256:befccf0e7e4089aa23926bb6f887a85c0d46c2a99e6de5c5ffdf5cb7957c5b34` (fleet v0.32.0 baseline) |
| GPU Layout | 4× L40S whole devices (`tensor-parallel-size=4`, no `gpumem`, `--disable-custom-all-reduce`) |
| Context / Output | `131,072` ctx (262K native) / `32,768` max completion (`2,048` when thinking OFF) |
| Memory & Batching | `--kv-cache-dtype=fp8`, `--gpu-memory-utilization=0.88`, `--max-num-seqs=16`, `--max-num-batched-tokens=8192`, `--enable-prefix-caching`, `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True` |
| Parsers | `--reasoning-parser=qwen3`, `--enable-auto-tool-choice`, `--tool-call-parser=qwen3_coder`, `--language-model-only` |
| Scaling | Always-on (`minReplicas: 1`, `maxReplicas: 1` — TP4 whole-card ceiling) |
| Probes | `livenessProbe`: `15s × 2` (`initialDelaySeconds: 180`); `startupProbe`: `30s × 60` |

## Files

| File | Purpose |
|---|---|
| `pvc.yaml` | 150 GiB RWX `nfs-models` PVC (`qwen35-122b`) for weights (`/data/model`) and helper venv (`/data/venv`) |
| `inferenceservice.yaml` | KServe InferenceService (initContainer weight download + vLLM v0.32.0 TP4 server) |
| `details.yaml` | Gateway v2 model card ConfigMap (`qwen35-122b-details`, `mode: "api"`) |
| `test.py` | 35-check public-edge gateway battery (+ `RUN_STRESS=1` `s1`–`s7` stress & `prompt_logprobs` suite) |
| `README.md` | Deployment guide and runtime reference |
| `CLAUDE.md` | Operational notes, measured startup metrics, and incident history |

## Deploy

Apply each file separately (never concatenate; for updates, `kubectl delete isvc qwen35-122b -n models`, wait for the old pod/revision to clear, and re-apply — never `kubectl patch`, never delete the PVC):

```bash
kubectl apply -f models/qwen35-122b/pvc.yaml
kubectl apply -f models/qwen35-122b/inferenceservice.yaml
kubectl apply -f models/qwen35-122b/details.yaml
```

## Verify at Startup

Check predictor pod logs (`kserve-container`) for:
- `Model loading took ~28.92 GiB memory` (per L40S, 4× TP)
- `Using FLASHINFER attention backend` (`kv_cache_dtype=torch.float8_e4m3fn`, `arch=sm89`), `MarlinFP8ScaledMMLinearKernel`, `Triton/FLA GDN prefill kernel`, `TRITON Fp8 MoE`
- `Available KV cache memory: ~8.12 GiB` → `GPU KV cache size: ~1,284,125 tokens` (`9.80×` concurrency at `131,072` ctx)
- `enable_prefix_caching=True` with hybrid Mamba/attention page alignment (`2096` tokens)
- `init engine ... took ~115 s` and `Application startup complete.`

## Testing

```bash
# Public edge (preferred; TLS verified + Tyk auth)
GW_URL=https://<aleph-host> TYK_KEY="$TYK_KEY" \
  python3 models/qwen35-122b/test.py

# Include heavy concurrent burst + sustained stress (deployment validation)
RUN_STRESS=1 GW_URL=https://<aleph-host> TYK_KEY="$TYK_KEY" \
  python3 models/qwen35-122b/test.py
```

Last verified run (2026-12-10, authenticated edge): **32 PASS / 3 EXP / 0 FAIL / 0 SKIP of 35** — always-on ready, streaming, tools + multi-turn continuation, managed thinking ON/OFF/budget/stream with answer assertions, meta-tasks, Anthropic `/v1/messages` + `count_tokens` parity, `/v1/completions` `prompt_logprobs` smoke (`200`), and guardrails; 0 OOMs and 0 container restarts.

## Thinking Mode & Quirks

- **Binary toggle** via gateway `param_translation.thinking` (`chat_template_kwargs.enable_thinking`): default **ON** (exposes `reasoning`), OFF (`reasoning_effort: "none"` or Anthropic `thinking.type: "disabled"`) suppresses reasoning and caps `max_tokens` to `2048`.
- **Vision is disabled** (`--language-model-only`): image inputs return HTTP `400 vision_unsupported`.
- **`/v1/completions` `prompt_logprobs` (`echo=true, logprobs=1`)**: handled safely on vLLM `v0.32.0` (`util 0.88`, `max-num-batched-tokens=8192`, fused `_topk_log_softmax_kernel`); previously OOM-crashed `v0.20.2` at `util 0.95`.
