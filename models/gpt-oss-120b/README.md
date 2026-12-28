# GPT-OSS 120B

OpenAI's open-weight **gpt-oss-120b** — a large MoE reasoning model (117B total / 5.1B active, 128 experts with 4 active, MXFP4). Text-only, configurable reasoning effort, native tool calling via the harmony format, near-parity with o4-mini on reasoning benchmarks. Served across 2× L40S.

## What it does
- **Reasoning** (always-on): effort `low` / `medium` / `high` via `reasoning_effort`. No fully-off mode — lowest is `low`.
- **Tool calling**: native harmony function calling; structured outputs.
- **Context**: 128K native, served at 131,072.
- **Text only** — images are rejected with `400 vision_unsupported`.

## Thinking, through the gateway
This is a **managed-thinking** model:
- **ON** (`reasoning_effort: medium/high`, or Anthropic `thinking: enabled`) → chain-of-thought is returned in the **`reasoning`** field (OpenAI) / a **`thinking`** content block (Anthropic), including in streaming.
- **OFF** (`reasoning_effort: none` / Anthropic `thinking: disabled`) → reasoning is stripped **and** `max_tokens` is capped to 2048, so the client sees only a direct answer.
- A caller `thinking_token_budget` fakes a token cap (gpt-oss has no native budget) by limiting `max_tokens`.

## Call it
```bash
# OpenAI — reasoning on
curl $GW/v1/chat/completions -d '{"model":"gpt-oss-120b",
  "messages":[{"role":"user","content":"Design a REST API for a todo app."}],
  "reasoning_effort":"high","max_tokens":16000}'
# Anthropic — thinking on
curl $GW/v1/messages -d '{"model":"gpt-oss-120b","max_tokens":16000,
  "messages":[{"role":"user","content":"Design a REST API for a todo app."}],
  "thinking":{"type":"enabled","budget_tokens":8000}}'
```

## Resources
- 2× L40S (whole devices, no `gpumem`), **TP2**, `--disable-custom-all-reduce` (L40S PCIe topology, no NVLink P2P), `vllm/vllm-openai:v0.34.0@sha256:20fdb089…`, `util 0.88`, `--kv-cache-dtype fp8`, `--enable-prefix-caching`, `--max-num-seqs 16`, `--max-num-batched-tokens 8192`, `livenessProbe 15s×2`.
- Weights ~60 GB on PVC (`gpt-oss-120b`, init skips `pip install` when cached). Always-on (`minReplicas: 1`, `maxReplicas: 1`, `scaleTarget: 16`).

## Testing
The 38-check battery runs against the gateway:
```bash
GW_URL=https://inference.vulcan.alliancecan.ca TYK_KEY=<key> python3 models/gpt-oss-120b/test.py
# or in-pod (keyless diagnostic):
cat models/gpt-oss-120b/test.py | kubectl exec -i -n models deploy/model-gateway -c gateway -- python3 -
```
Last run (2026-12-28, vLLM `v0.34.0`, in-pod keyless after clean delete+reapply): **35 PASS / 3 EXP / 0 FAIL / 0 SKIP of 38** — managed thinking ON/OFF + token-budget + streaming reasoning, harmony tools, Anthropic parity, `/v1/completions` `prompt_logprobs`, **TP2 prefix-cache repeat (`vllm#31422` confirmed fixed on `v0.34.0`)**, 8×2 burst (`16/0`), recovery, meta-tasks, and guardrails. Startup (2× whole L40S TP2): `TRITON_ATTN` + `MARLIN Mxfp4 MoE` + `PYNCCL`, weights `114.32 s`, **`2.95 GiB`/GPU fp8 KV → `305,436` tokens (`2.33×` @ 131K)**, engine init `45.29 s`, 0 OOMs, 0 restarts.

## Source
[HuggingFace: openai/gpt-oss-120b](https://huggingface.co/openai/gpt-oss-120b) · Apache-2.0
