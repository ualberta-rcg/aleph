# MedGemma 27B IT

Google's **MedGemma 27B Instruct** — a medical multimodal model (Gemma 3-based, SigLIP medical image encoder) for radiology image understanding, clinical text, and medical Q&A. Served across 2× L40S (TP2).
[HuggingFace: google/medgemma-27b-it](https://huggingface.co/google/medgemma-27b-it) · Gemma license (**gated — HF_TOKEN required**)

## What it does
- **Medical multimodal**: text + medical images (up to 5 per prompt) via OpenAI `image_url` content blocks.
- **Context** 128K native, served at 32K (VRAM-limited: 27B BF16 ≈ 54 GB on 2× L40S). No tools, no reasoning mode.
- **Research use** — not for unsupervised clinical decisions.

## Call it
```bash
curl $GW/v1/chat/completions -H 'Content-Type: application/json' -d '{
  "model": "medgemma-27b-it",
  "messages": [{"role": "user", "content": [
    {"type": "text", "text": "What findings are visible in this chest X-ray?"},
    {"type": "image_url", "image_url": {"url": "data:image/png;base64,..."}}
  ]}],
  "max_tokens": 300
}'
```

## Resources
- 2× L40S (whole devices, TP2), `--disable-custom-all-reduce` (PCIe topology), `vllm/vllm-openai:v0.34.0@sha256:20fdb089…`, bfloat16 weights + `fp8` KV cache (`--gpu-memory-utilization=0.88`, `--enable-prefix-caching`, `--max-num-batched-tokens=4096`), `--trust-remote-code`. Weights ~54 GB on PVC `medgemma-27b-it` at `/data/model` (gated repo).
- Scale-to-zero: 15-min idle retention, wake-on-demand; cold start ~2–3 min.

## Testing
The non-reasoning battery runs inside the gateway pod (first check wakes a scaled-to-zero model):
```bash
# External via public edge + Tyk auth (preferred)
GW_URL=https://inference.vulcan.alliancecan.ca TYK_KEY=<key> python3 models/medgemma-27b-it/test.py

# Or inside the gateway pod (no auth)
cat models/medgemma-27b-it/test.py | kubectl exec -i -n models deploy/model-gateway -c gateway -- python3 -
```
Last run (2026-12-28, vLLM `v0.34.0`, in-pod keyless after clean delete+reapply): **25 PASS / 2 EXP / 0 FAIL / 1 SKIP of 28** — includes exact `"Paris"` answer checks, single (`Green`) + multi-image (`2`) vision, `/v1/completions` `prompt_logprobs`, 4×2 burst (`8/0`), and recovery. Startup (2× L40S TP2): `TRITON_ATTN` + `PYNCCL`, weights `30.55 s`, **`11.76 GiB`/GPU fp8 KV → `228,380` tokens (`6.97×` @ 32K)**, engine init `70.76 s`, 0 OOMs, 0 restarts.

## Source
[HuggingFace: google/medgemma-27b-it](https://huggingface.co/google/medgemma-27b-it) · Gemma license (gated)
