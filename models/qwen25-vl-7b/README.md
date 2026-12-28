# Qwen2.5-VL-7B

Qwen2.5-VL-7B-Instruct — compact vision-language model with tool calling, images + video (1× GPU slice).

## Deployment

```bash
# Apply PVC (if not already created)
kubectl apply -f pvc.yaml

# Apply InferenceService
kubectl apply -f inferenceservice.yaml

# Apply model card ConfigMap
kubectl apply -f details.yaml
```

## Testing

The test runs from the gateway pod against the in-cluster gateway endpoint.

```bash
# Copy test to gateway pod
cat test.py | kubectl exec -i -n models <gateway-pod> -c gateway -- tee /tmp/test_qwen25_vl_7b.py

# Run (pod must be warm — wake with a request first if scaled to zero)
kubectl exec -n models <gateway-pod> -c gateway -- python3 /tmp/test_qwen25_vl_7b.py
```

Last run (2026-12-28, vLLM `v0.34.0`, in-pod keyless after clean delete+reapply): **26 PASS / 1 EXP / 0 FAIL / 1 SKIP of 28** — includes exact `"Paris"` answer checks (OpenAI + Anthropic), vision single + multi-image, `hermes` tools, `/v1/completions` `prompt_logprobs`, 8×2 concurrent burst (`16/0`), and recovery (1 SKIP = `guard_embed` when first embed model is cold). Startup (L40S 32 GiB slice): `FLASH_ATTN` bf16 KV (uncalibrated fp8 KV corrupted outputs and was removed), explicit `--kv-cache-memory-bytes 5368709120` (**`93,568` KV tokens = `1.43×` @ 65K**), weights `10.28 s`, engine init `33.17 s`, 0 OOMs, 0 restarts.

## Key Configuration

| Setting | Value |
|---------|-------|
| vLLM | `v0.34.0@sha256:20fdb089…` |
| Tensor Parallel | 1 (HAMi vGPU slice) |
| GPU Memory | 32 GB (`gpumem: 32768`, requests & limits matched) |
| KV Cache | bf16, explicit 5 GiB (`--kv-cache-memory-bytes 5368709120`, `93,568` tok) |
| Context Window | 65,536 tokens |
| Max Completion | 16,384 tokens |
| Reasoning Parser | None (non-reasoning model) |
| Tool Call Parser | hermes |
| Vision | Yes (images + video, up to 20 images, 1 video) |
| Scale-to-Zero | 15m idle (`minReplicas: 0`, `maxReplicas: 2`) |
| Cold Start | ~1–2 minutes (cached init skips `pip install`) |

## Model Highlights

- **Vision-language**: Dynamic resolution images, video up to 1+ hour, OCR, chart parsing
- **Compact**: 7B dense + ViT, fits on a single HAMi GPU slice (32 GB)
- **Tool calling**: Hermes parser for function calling (conservative on tool_choice='auto')
- **65K context**: Extended beyond native 32K using MRoPE position encoding
- **Apache-2.0** license
