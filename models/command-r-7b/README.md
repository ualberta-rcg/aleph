# Command R 7B

Cohere Command R 7B RAG-optimized chat model, served via vLLM.
[HuggingFace](https://huggingface.co/CohereForAI/c4ai-command-r7b-12-2024)

## Resource Requirements

| Resource | Request | Limit |
|----------|---------|-------|
| GPU | 1x HAMi slice (L40S, 32,768 MiB) | 1x HAMi slice (32,768 MiB) |
| Memory | 16Gi | 32Gi |
| Storage | PVC: `command-r-7b` (30Gi RWX `nfs-models`) | - |
| Runtime | `vllm/vllm-openai:v0.34.0@sha256:20fdb089…` (bf16 weights, fp8 KV, prefix caching) | - |

## API Endpoint

```bash
curl -X POST http://<gateway>/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "model": "command-r-7b",
    "messages": [{"role": "user", "content": "Hello!"}],
    "max_tokens": 50
  }'
```

## Scaling

| Setting | Value |
|---------|-------|
| minReplicas | 0 (scale to zero, maxReplicas: 1) |
| idle_retention | 15m |
| Context Window | 65536 tokens |
| Streaming | Yes |

## Deploy

```bash
kubectl apply -f details.yaml
kubectl apply -f inferenceservice.yaml
```

## Notes

- Multilingual, RAG-optimized
- Custom params: top_p, top_k, repetition_penalty

## Testing
The non-reasoning battery, including output limits, sustained load and a final recovery request, runs inside the gateway pod (first check wakes a scaled-to-zero model):
```bash
cat models/command-r-7b/test.py | kubectl exec -i -n models deploy/model-gateway -c gateway -- python3 -
```
Last run (2026-12-28, vLLM `v0.34.0`, in-pod keyless after clean delete+reapply): **21 PASS / 5 EXP / 0 FAIL / 0 SKIP of 26** — includes `/v1/completions` `prompt_logprobs` regression, answer/stop/model-echo/truncation assertions, meta-tasks, Anthropic parity, tools/vision guards, **sustained load `2,610 passed / 0 failed` (30 concurrent × 150s, ~925 gen tok/s, 1.1% KV)**, and post-load recovery. Startup (L40S 32 GiB slice): `FLASHINFER` `fp8_e4m3fn` KV, weights `13.14 s`, **`345,127` KV tokens (`5.27×` @ 65K)**, engine init `26.04 s`, 0 restarts, 0 OOMs. (Authenticated public-edge run still relies on operator credentials.)

Running `models/command-r-7b/test.py` runs the whole battery. The load portion
defaults to 30 concurrent requests for 150 seconds, with up to 200 output tokens
per request; in-flight requests have a 120-second timeout. `CONC`, `DURATION` and
`MAX_TOKENS` adjust the workload size, not which checks run. The dated result
above covers the original functional checks, not the newly combined battery.
