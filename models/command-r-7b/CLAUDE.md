# command-r-7b

**Type**: Chat LLM (7B, vLLM, GPU)
**Model**: CohereForAI/c4ai-command-r7b-12-2024
**Endpoint**: POST /v1/chat/completions (OpenAI-compatible)
**Runtime**: vLLM on HAMi GPU slice

## Naming
- Card id: `command-r-7b`
- ISVC name: `command-r-7b`
- PVC: `command-r-7b` (weights at `/data/model`, helper venv at `/data/venv`)
- served-model-name: `command-r-7b`
- All names match — no `upstream_model_id` mapping needed.

## Key details
- 7B parameter RAG-optimized multilingual chat model from Cohere (`Cohere2ForCausalLM`).
- vLLM `v0.34.0@sha256:20fdb089454afbb324efa4110a2c025ff7b27cc1a086e07aa580b18df8ad1ce1` on 32 GiB HAMi slice (`requests` and `limits` matched), `util 0.88`, `--kv-cache-dtype=fp8`, `--enable-prefix-caching`, `--max-num-seqs=24`, `--max-num-batched-tokens=8192`, `HF_HUB_OFFLINE=1`, `expandable_segments:True`, `livenessProbe 15s×2`.
- Supports system prompts, streaming.
- Tools: NOT supported (rejected with 400).
- Vision: NOT supported (rejected with 400).
- Custom params: top_p, top_k, repetition_penalty (passthrough).
- scale_to_zero: true, 15m idle retention.

## Validation (2026-12-28 — vLLM v0.34.0 upgrade)
- Clean delete-ISVC + per-file reapply (PVC `command-r-7b` preserved): **21 PASS / 5 EXP / 0 FAIL / 0 SKIP of 26** (in-pod keyless), including `/v1/completions` `prompt_logprobs`, **2,610/0 sustained load (30×150s, ~925 gen tok/s, 1.1% KV)**, and recovery.
- Measured startup (L40S 32 GiB slice): `FLASHINFER` `fp8_e4m3fn` KV on SM89, weights `13.14 s`, `10.22 GiB` KV → **`345,127` tokens (`5.27×` @ 65,536 ctx)**, engine init `26.04 s` (`torch.compile` `12.91 s`), 0 OOMs, 0 restarts. Verified idle scale-to-zero cleanly after test.

## Validation (2026-06-10)
- 16/16 tests passed through gateway
- OpenAI: basic chat, system prompt, high/low temp, short max_tokens, streaming, tools rejected, vision rejected, reasoning effort ignored, custom params (top_p, repetition_penalty)
- Anthropic: basic, system, streaming, tools rejected, vision rejected
