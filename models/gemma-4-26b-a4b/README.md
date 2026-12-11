# Gemma 4 26B A4B

Google **Gemma 4 26B A4B** (`google/gemma-4-26B-A4B-it`, Apache-2.0) — multimodal sparse MoE (25.2B total / 3.8B active, 128 experts, on-the-fly FP8) with text + image input, toggle thinking (`enable_thinking`), and native tool calling (`gemma4`) on 1× L40S.

## Serving Config

| Setting | Value |
|---|---|
| Engine | `vllm/vllm-openai:v0.34.0@sha256:20fdb089454afbb324efa4110a2c025ff7b27cc1a086e07aa580b18df8ad1ce1` |
| GPU Layout | 1× L40S whole device (`tensor-parallel-size=1`, no `gpumem`) |
| Context / Output | `131,072` ctx (256K native) / `8,192` max completion (`2,048` when thinking OFF) |
| Memory & Batching | `--quantization fp8`, `--kv-cache-dtype fp8`, `--gpu-memory-utilization 0.88`, `--max-num-seqs 8`, `--max-num-batched-tokens 4096`, `--enable-prefix-caching`, `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True` |
| Multimodal & Parsers | `--limit-mm-per-prompt '{"image": 16}'` (base64 inline), `--reasoning-parser gemma4`, `--enable-auto-tool-choice`, `--tool-call-parser gemma4` |
| Scaling | Always-on (`minReplicas: 1`, `maxReplicas: 4`, `scaleTarget: 8`) |
| Probes | `livenessProbe`: `15s × 2` (`initialDelaySeconds: 120`); `startupProbe`: `30s × 40` |

## Files

| File | Purpose |
|---|---|
| `pvc.yaml` | 60 GiB RWX `nfs-models` PVC (`gemma-4-26b-a4b-data`) for weights (`/data/model`) and helper venv (`/data/venv`) |
| `inferenceservice.yaml` | KServe InferenceService (initContainer weight download + vLLM v0.34.0 TP1 server) |
| `details.yaml` | Gateway v2 model card ConfigMap (`gemma-4-26b-a4b-details`, `mode: "api"`) |
| `test.py` | 36-check authenticated gateway battery (vision, tools + continuation, thinking, Anthropic parity, `prompt_logprobs` smoke) |
| `README.md` | Deployment guide and runtime reference |
| `CLAUDE.md` | Operational notes, measured startup metrics, and incident history |

## Deploy

Apply each file separately (for updates, `kubectl delete isvc gemma-4-26b-a4b -n models`, wait for the old pod/revision to clear, and re-apply — never `kubectl patch`, never delete the PVC):

```bash
kubectl apply -f models/gemma-4-26b-a4b/pvc.yaml
kubectl apply -f models/gemma-4-26b-a4b/inferenceservice.yaml
kubectl apply -f models/gemma-4-26b-a4b/details.yaml
```

## Verify at Startup

Check predictor pod logs (`kserve-container`) for:
- `Using AttentionBackendEnum.TRITON_ATTN backend` (heterogeneous `head_dim` 256/512 on SM89), `CutlassFP8ScaledMMLinearKernel`, `TRITON Fp8 MoE`, `FlashInfer` top-p/top-k sampling
- `Model loading took ~25.65 GiB memory` (~`67.5 s` NFS load, online FP8 quant ~`1.1 s`)
- `Available KV cache memory: ~12.48 GiB` → `GPU KV cache size: ~702,048 tokens` (`5.36×` concurrency at `131,072` ctx)
- `enable_prefix_caching=True`, `init engine ... took ~80 s`, and `Application startup complete.`

## Testing

```bash
GW_URL=https://<aleph-host> TYK_KEY="$TYK_KEY" \
  python3 models/gemma-4-26b-a4b/test.py
```

Last verified run (2026-12-11, authenticated edge): **34 PASS / 2 EXP / 0 FAIL / 0 SKIP of 36** — always-on ready, streaming, single + multi-image vision, tools + multi-turn continuation, managed thinking ON/OFF/budget/stream with answer assertions, meta-tasks, Anthropic `/v1/messages` + `count_tokens` parity, `/v1/completions` `prompt_logprobs` smoke (`200` in `0.1s`), and guardrails.

## Thinking Mode & Quirks

- **Binary toggle** via gateway `param_translation.thinking` (`chat_template_kwargs.enable_thinking`): default **ON** (exposes `reasoning`), OFF (`reasoning_effort: "none"` or Anthropic `thinking.type: "disabled"`) suppresses reasoning and caps `max_tokens` to `2048`. Sending raw `reasoning_effort` without the card's `enable_thinking` translation yields no trace.
- **Vision**: supports up to 16 inline base64 images per prompt (external URLs are not fetched from compute nodes).
- **`/v1/completions` `prompt_logprobs` (`echo=true, logprobs=1`)**: handled cleanly on vLLM `v0.34.0` (`util 0.88`, `fp8` KV, `max-num-batched-tokens=4096`); previously OOM-crashed `v0.20.2` at `util 0.92`.
