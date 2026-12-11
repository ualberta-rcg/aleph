# GPT-OSS 20B

OpenAI **gpt-oss-20b** (`openai/gpt-oss-20b`, Apache-2.0) — lightweight sparse MoE reasoning model (21B total / 3.6B active, MXFP4) with configurable reasoning effort (`low`/`medium`/`high`) and native harmony tool calling. Text-only; served on a 24 GiB L40S HAMi vGPU slice.

## Serving Config

| Setting | Value |
|---|---|
| Engine | `vllm/vllm-openai:v0.34.0@sha256:20fdb089454afbb324efa4110a2c025ff7b27cc1a086e07aa580b18df8ad1ce1` |
| GPU Layout | 1× L40S HAMi slice (`nvidia.com/gpu: 1`, `nvidia.com/gpumem: 24576`, TP1) |
| Context / Output | `131,072` ctx / `32,768` max completion (`2,048` when thinking OFF) |
| Memory & Batching | `--kv-cache-dtype fp8`, `--gpu-memory-utilization 0.85`, `--max-num-seqs 8`, `--max-num-batched-tokens 8192`, `--enable-prefix-caching`, `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True` |
| Parsers | `--reasoning-parser openai_gptoss`, `--enable-auto-tool-choice`, `--tool-call-parser openai` |
| Scaling | Always-on (`minReplicas: 1`, `maxReplicas: 4`, `scaleTarget: 8`, `timeout: 600`) |
| Probes | `livenessProbe`: `15s × 2` (`initialDelaySeconds: 120`); `startupProbe`: `15s × 40` |

## Files

| File | Purpose |
|---|---|
| `pvc.yaml` | 40 GiB RWX `nfs-models` PVC (`gpt-oss-20b`) holding weights at `/data` |
| `inferenceservice.yaml` | KServe InferenceService (initContainer weight download + vLLM v0.34.0 TP1 server) |
| `details.yaml` | Gateway v2 model card ConfigMap (`gpt-oss-20b-details`, `mode: "api"`) |
| `test.py` | 35-check authenticated gateway battery (effort reasoning, harmony tools + continuation, Anthropic parity, `prompt_logprobs` smoke) |
| `README.md` | Deployment guide and runtime reference |
| `CLAUDE.md` | Operational notes, measured startup metrics, and incident history |

## Deploy

Apply each file separately (for updates, `kubectl delete isvc gpt-oss-20b -n models`, wait for the old pod/revision to clear, and re-apply — never `kubectl patch`, never delete the PVC):

```bash
kubectl apply -f models/gpt-oss-20b/pvc.yaml
kubectl apply -f models/gpt-oss-20b/inferenceservice.yaml
kubectl apply -f models/gpt-oss-20b/details.yaml
```

## Verify at Startup

Check predictor pod logs (`kserve-container`) for:
- `Using TRITON_ATTN attention backend` and `Using MARLIN Mxfp4 MoE backend`
- `Model loading took ~13.7 GiB memory` (~`14 s` load)
- `Available KV cache memory: ~5.47 GiB` → `GPU KV cache size: ~410,885 tokens` (`3.13×` concurrency at `131,072` ctx)
- `init engine ... took ~32 s`, and `Application startup complete.`

## Testing

```bash
GW_URL=https://<aleph-host> TYK_KEY="$TYK_KEY" \
  python3 models/gpt-oss-20b/test.py
```

Last verified run (2026-12-11, authenticated edge): **32 PASS / 3 EXP / 0 FAIL / 0 SKIP of 35** — always-on ready, streaming, harmony tools + multi-turn continuation, managed thinking ON/OFF/budget/stream with answer assertions, meta-tasks, Anthropic `/v1/messages` + `count_tokens` parity, `/v1/completions` `prompt_logprobs` smoke (`200` in `0.6s`), and guardrails.

## Thinking Mode & Quirks

- **Effort mode** (`low` / `medium` / `high` via `reasoning_effort`): gpt-oss always reasons internally (no fully-off engine mode). When OFF (`reasoning_effort: "none"` or Anthropic `thinking.type: "disabled"`), the gateway sends `low` effort, strips the `reasoning` field, and caps `max_tokens` to `2048`.
- **Text-only**: image inputs return HTTP `400 vision_unsupported`.
- **`/v1/completions` `prompt_logprobs` (`echo=true, logprobs=1`)**: handled cleanly on vLLM `v0.34.0` (`util 0.85`, `fp8` KV, `max-num-batched-tokens=8192`); previously OOM-crashed `v0.20.2` at `util 0.90` on the 24 GiB slice.
