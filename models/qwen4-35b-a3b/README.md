# qwen4-35b-a3b

Qwen4-35B-A3B-FP8 — first Qwen4-family model on Aleph. 35B-total / 3B-active MoE
(256 experts, 8 routed + 1 shared) with **hybrid attention** (3× Gated DeltaNet
linear attention → 1× Qwen Sparse Attention per block, 40 layers) giving a native
**1,048,576-token context** at ~10 KB/token KV. Native vision-language (image +
video), tools, and effort-level thinking (`reasoning_effort`: off/low/high/xhigh,
model default high; `preserve_thinking` retains reasoning across turns). Plus a 20B
n-gram embedding (offloaded to host RAM by vLLM) and MTP speculative decoding.
Apache-2.0, ungated. Served per the official vLLM recipe adapted for L40S (SM89).

## Purpose and supported API

- Public ID / ISVC / PVC: `qwen4-35b-a3b` · card ConfigMap `qwen4-35b-a3b-details`
- OpenAI chat: `POST /v1/chat/completions` (tools, vision via `image_url` /
  `video_url` content blocks — base64, never external URLs; up to 32 images / 8
  videos per prompt) · Anthropic: `POST /v1/messages` (+ `count_tokens`)
- Thinking: `reasoning_effort` none/low/high/xhigh (no medium on this model —
  medium maps to high, max to xhigh). Thinking sampling temp 1.0 / top_p 0.95 /
  top_k 20; non-thinking temp 0.7 / top_p 0.8 / presence_penalty 1.5.
- Limits: context 524288 (of 1M native — raise candidate), max output 131072.

## Deploy and use

```bash
# from the repo root, each file its own apply (via a control-plane admin shell):
kubectl apply -f models/qwen4-35b-a3b/pvc.yaml
kubectl apply -f models/qwen4-35b-a3b/inferenceservice.yaml
kubectl apply -f models/qwen4-35b-a3b/details.yaml

# test through the public edge:
GW_URL=https://<aleph-host> TYK_KEY=<key> MODEL=qwen4-35b-a3b \
  python3 models/qwen4-35b-a3b/test.py
```

Updates: edit source, `kubectl delete isvc qwen4-35b-a3b -n models`, wait for old
pods AND revisions to clear, re-apply. Never patch the spec; never delete the PVC.

Example:

```bash
curl -s "$GW_URL/v1/chat/completions" -H "Authorization: Bearer $TYK_KEY" \
  -H 'Content-Type: application/json' -d '{
    "model": "qwen4-35b-a3b",
    "messages": [{"role": "user", "content": "Capital of France? One word."}],
    "reasoning_effort": "none", "max_tokens": 20, "temperature": 0}'
# -> {"choices":[{"message":{"content":"Paris", ...}}], ...}
```

## Tested configuration

- Image: `vllm/vllm-openai:qwen4@sha256:5db74326d369be645e368454e81e0fd46e5bc0b383996254838bd776ebcd88ae`
  (official dedicated qwen4 tag, pushed 2026-12-04, cu132 = node drivers 595.71.05).
  Fleet pin v0.32.0 predates the `qwen4_moe` arch — this is the operator-approved
  specific newer version, digest-pinned (never `latest`).
- 2× whole L40S (TP2, no gpumem, HAMi whole-device), fp8 checkpoint (39.7 GB GPU
  weights, ~20 GB/card at util 0.90), **fp8 KV** (recipe's nvfp4 has no SM89
  backend), `--attention-config.indexer_kv_dtype fp8`, MTP speculative (3 tokens),
  qwen4 tool + reasoning parsers, `--trust-remote-code`, `--max-model-len 524288`,
  max-num-seqs 16, prefix caching, image 32 / video 8.
- Always-on (operator order 2026-12-04): min 1 / max 1, idle retention 15m. First deploy: ~57 GB download.
- Resources: cpu 8/16, memory 48Gi/96Gi (20.5 GB host-RAM n-gram offload), shm 16Gi.

## Files

| File | Purpose |
|---|---|
| `pvc.yaml` | 80Gi RWX `nfs-models` claim for weights + helper venv |
| `inferenceservice.yaml` | ISVC: initContainer staging + vLLM serve config |
| `details.yaml` | Gateway card (effort thinking, vision+tools+video) |
| `test.py` | Full battery incl. wake, thinking levels, vision, workload |
| `README.md` / `CLAUDE.md` | This file; research + decisions + quirks |

## Verify at startup

Measured on first deploy (2026-12-04, rack16-11 TP2):
- `Model loading took 19.15 GiB memory and 75.7 seconds` (weights 66s, 33 shards, 56.03 GiB checkpoint)
- `GPU KV cache size: 2,956,511 tokens, Maximum concurrency for 524,288 tokens per request: 5.64x` (fp8 KV, 19.0 GiB/worker)
- PLE n-gram embedding: `Initialized PLE embedding … weight_device=cpu, pinned=True` (host-RAM offload, ~20.5 GB)
- tiktoken via Rust frontend: `loading tokenizer with riptoken (BPE file) path=/data/model/tiktoken.model`
- Cold start: first deploy ~10 min total (incl. 56 GB download); cached wake ~4-5 min

## Validation and limitations

2026-12-04: deployed + battery **42 PASS / 2 EXP / 0 FAIL / 3 SKIP** of 47 (in-pod
keyless run; SKIPs = env-gated video ×2 and the boundary probe). Settings iteration:
one FAIL found and fixed — Anthropic think-OFF at max_tokens ≥ 4096 hit the qwen4
engine's conflicting-thinking-params 400 (see CLAUDE.md); card `off` changed to
`reasoning_effort: "none"`, battery re-run clean. **512K boundary probe PASS**:
exactly 522,240 prompt tokens, 3/3 ALEPH markers recalled, first token 39.0s
(~13.4k tok/s effective prefill). Pressure: s4 8×~8k-prefill burst 1.3s wall,
s6 20-mix sustained 20/20, 0 OOM/EngineDead in pod logs, 0 restarts. Clean
delete + repo-file redeploy proof: battery re-passed incl. wake-from-zero.

Video input documented but **not battery-tested** (no inline video fixture) —
`video_url` blocks pass through the same path as qwen38-27b. Untested: >524288
context (the KV pool supports the full native 1M — raise candidate), xhigh default
burn on agentic workloads. Public-edge authenticated run not yet executed from
the login node (ops tooling blocked credential sourcing this session) — in-pod
keyless path used; run the standard public-edge battery when convenient.
