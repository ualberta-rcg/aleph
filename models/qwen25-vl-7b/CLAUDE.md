# Qwen2.5-VL-7B Model Card

## Identity
- **Model**: Qwen/Qwen2.5-VL-7B-Instruct (7B dense + ViT, vision-language)
- **Type**: Chat (vision + text + tools, no thinking/reasoning mode)
- **Framework**: vLLM `v0.34.0@sha256:20fdb089454afbb324efa4110a2c025ff7b27cc1a086e07aa580b18df8ad1ce1`, tensor-parallel 1
- **Source**: https://huggingface.co/Qwen/Qwen2.5-VL-7B-Instruct

## Capabilities
- **Vision**: ✅ Dynamic resolution images, video, up to 20 images per prompt, object grounding
- **Tool Calling**: ✅ Hermes parser (forced via ISVC — model has no native tool_call_parser)
- **Thinking/Reasoning**: ❌ No — not a reasoning model
- **Context**: 32K native, 128K with YaRN (not recommended for VL tasks). Deployed at 65K.
- **Architecture**: Qwen2.5-based, 7B dense (28 layers, GQA 28Q/4KV) + ViT (32 layers)
- **Video**: Up to 1+ hour, temporal grounding, dynamic FPS

## vLLM Args
```
vllm serve /data
--served-model-name=qwen25-vl-7b
--port=8080
--tensor-parallel-size=1
--max-model-len=65536
--dtype=bfloat16
--gpu-memory-utilization=0.90
--trust-remote-code
--limit-mm-per-prompt={"image":20,"video":1}
--enable-auto-tool-choice
--tool-call-parser=hermes
```

Env: `HF_HUB_CACHE=/tmp/hf-cache`, `VLLM_WORKER_MULTIPROC_METHOD=spawn`

## Recommended Sampling
- Deterministic (vision analysis): near-greedy, `repetition_penalty=1.05`
- General chat: `temperature=0.2`, `top_p=0.9`

## Resources
- **GPU**: 1× GPU (HAMi vGPU slice, 32 GB gpumem)
- **CPU**: 4 req / 8 limit
- **Memory**: 24Gi req / 32Gi limit
- **SHM**: 8Gi (emptyDir Memory)
- **Cold start**: ~2 minutes (15 GB BF16 + ViT over NFS + vLLM init)
- **Fits on any GPU node** — single GPU, can coexist with other workloads

## Special Notes
- **Vision model** — images, video, OCR, chart/document parsing, visual localization
- **Tool calling forced** via hermes parser — model has no native tool_call_parser, may be conservative on tool_choice='auto'
- **Non-reasoning** — no thinking/reasoning mode
- **max-model-len=65536** — 65K context (exceeds 32K native, uses model's MRoPE position encoding)
- **limit-mm-per-prompt** allows 20 images + 1 video per request
- **gpumem=32768** — 32 GB HAMi VRAM slice (model ~15 GB + ViT + KV cache)
- **init container** downloads weights from HF on first deploy
- **Apache-2.0** license

## Test Results (2026-12-28 — vLLM v0.34.0 upgrade)
- **26 PASS / 1 EXP / 0 FAIL / 1 SKIP of 28** (in-pod keyless after clean delete+reapply, PVC `qwen25-vl-7b-data` kept at `/data`).
- **Two v0.34.0 findings fixed during settings iteration:**
  1. `v0.34.0` `extensible_kv_cache` profiles a worst-case 65,536-token video warmup (`8.46 GiB` peak activation), leaving only `0.55–0.60 GiB` KV under `--gpu-memory-utilization` on a 32 GiB HAMi slice (`ValueError: 1.75 GiB KV needed`). Fix: `--kv-cache-memory-bytes 5368709120` (5 GiB explicit) + `--max-num-batched-tokens 4096`.
  2. **Uncalibrated `--kv-cache-dtype fp8` corrupts Qwen2.5-VL-7B outputs** (emitted garbage tokens like `addCriterion` / `matchCondition` with HTTP 200). Fix: keep default `bf16` KV cache (`FLASH_ATTN`) and enforce `"paris"` content assertions in `temp0` / `ant_temp0`.
- Measured startup (L40S 32 GiB slice): `FLASH_ATTN`, weights `10.28 s`, **`93,568` KV tokens (`1.43×` @ 65,536 ctx)**, engine init `33.17 s` (`torch.compile` `15.72 s`), MM cache hit rate `75%`, 8×2 burst `16/0`, 0 OOMs, 0 restarts.

## Test Results (2026-06-11)
**22/22 passed, 2 expected failures, 0 failed**

All OpenAI and Anthropic endpoints working:
- ✅ Basic chat, streaming, temp/top_p, stop sequences, system prompt
- ✅ Vision (OAI image_url) — correctly describes images and colors
- ✅ Vision (ANT image block) — correctly describes image content
- ✅ Tool calling: hermes parser active (model answered directly — conservative on auto)
- ✅ max_tokens=16k accepted
- ✅ No reasoning content (correct)
- ✅ Resources block with vram_mib
- ✅ Catalog: vision=True, tools=True, reasoning=False, ctx=65536, max_out=16384
- Cold start: ~120s

## Files
- `details.yaml` — ConfigMap (v2 card, supports_vision=true, supports_tools=true)
- `inferenceservice.yaml` — KServe ISVC (vLLM v0.20.2, TP1, gpumem 32GB, init container)
- `test.py` — 24-check gateway test with vision + tools
