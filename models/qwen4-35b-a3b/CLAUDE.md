# qwen4-35b-a3b Notes

## Purpose

First Qwen4-family model on Aleph (operator order 2026-12-04): Qwen4-35B-A3B-FP8,
2× L40S TP2, scale-to-zero. Chosen from the Qwen4 HF collection as the only
variant that fits 1–2 cards (FP8 = 39.7 GB GPU weights; BF16 ~73 GB needs TP4).

## Research (2026-12-04)

- HF card: https://huggingface.co/Qwen/Qwen4-35B-A3B-FP8 (Apache-2.0, ungated).
  Collection: https://huggingface.co/collections/Qwen/qwen4 (base + FP8 only).
- Official vLLM recipe: https://recipes.vllm.ai/Qwen/Qwen4-35B-A3B — dedicated
  image `vllm/vllm-openai:qwen4`, TP1 on 80 GB-class GPUs, nvfp4 KV + fp8 indexer
  cache, `qwen4` tool/reasoning parsers, MTP speculative 3 tokens,
  `--trust-remote-code`, `VLLM_USE_RUST_FRONTEND=1`, `--disable-flashinfer-autotune`.
- config.json: `qwen4_moe` / `Qwen4MoeForConditionalGeneration`; 40 layers
  (30 Gated DeltaNet linear + 10 Qwen Sparse Attention full-attn, 2 KV heads ×
  head_dim 256 → ~10 KB/token fp8 KV); MoE 256 experts (8+1 active, intermediate
  512); vocab 248,320; max_position_embeddings 1,048,576; PLE n-gram embedding at
  layer 2 (10M vocab, ~20B params → offloaded to host RAM ~20.5 GB); MTP 1 layer;
  ViT vision encoder (27 blocks, hidden 1152); FP8 block-wise 128×128 on routed
  experts only (everything else bf16). transformers 5.26.0.dev0 — brand-new arch.
- Fleet vLLM inventory at planning: v0.20.2 (old fleet), v0.32.0 (newest tag),
  0.29.0 digest (qwen38-27b), `latest` (qwen36-27b, pre-existing, do-not-touch).
  v0.32.0 CANNOT load `qwen4_moe` → operator-approved specific newer pin:
  **`vllm/vllm-openai:qwen4@sha256:5db74326d369be645e368454e81e0fd46e5bc0b383996254838bd776ebcd88ae`**
  (amd64/cu132, pushed 2026-12-04 by vllmbot; node drivers 595.71.05 = CUDA 13.2).
  Fallback engine if vLLM fails on SM89: `lmsysorg/sglang:qwen4-amd64@sha256:1a2931d9cb1e2815cc08b05b9c92a83a0e319ccf9514dc31ccb2affc8165f`
  (container-stanza swap only — same ISVC/card/test).
- Thinking: `reasoning_effort` **off/low/high/xhigh** (NO medium; model default
  high), `preserve_thinking` on by default; `enable_thinking=False` ==
  `reasoning_effort="off"`. Card: `mode: effort`, default high, medium→high,
  max→xhigh. Recommended sampling: thinking temp 1.0/top_p 0.95/top_k 20;
  non-thinking temp 0.7/top_p 0.8/top_k 20/presence_penalty 1.5.
- Precedent: qwen38-27b (Qwen3.8-27B-FP8) is the previous generation of this same
  hybrid-attention family, fleet-proven on L40S TP2 with fp8 + FlashInfer — its
  card (effort mode) and gotchas informed this deployment.

## Runtime

- Image: `vllm/vllm-openai:qwen4@sha256:5db74326…` (digest-pinned; never `latest`)
- Entry: `vllm serve /data/model --served-model-name=qwen4-35b-a3b --trust-remote-code
  --tensor-parallel-size=2 --max-model-len=524288 --kv-cache-dtype=fp8
  --attention-config.indexer_kv_dtype=fp8 --gpu-memory-utilization=0.90
  --max-num-seqs=16 --max-num-batched-tokens=8192 --enable-prefix-caching
  --disable-flashinfer-autotune --limit-mm-per-prompt={"image": 32, "video": 8}
  --reasoning-parser=qwen4 --enable-auto-tool-choice --tool-call-parser=qwen4
  --speculative-config={"method": "mtp", "num_speculative_tokens": 3,
  "index_share_for_mtp_iteration": true} --disable-custom-all-reduce --port=8080`
- Env: HF_HUB_OFFLINE=1, VLLM_WORKER_MULTIPROC_METHOD=spawn, VLLM_USE_RUST_FRONTEND=1,
  OMP_NUM_THREADS=1, PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True

## Deviations from the official recipe (all L40S/SM89-driven)

| Setting | Recipe | Ours | Why |
|---|---|---|---|
| TP | 1 (H100/H200/B200/B300) | 2 + `--disable-custom-all-reduce` | 48 GB cards; L40S PCIe/NODE topology → NCCL |
| KV dtype | nvfp4 | **fp8** | nvfp4 has NO backend on SM89 (qwen38-27b crashloop-proven: worker ValueError) |
| max-model-len | auto | 524288 | deterministic fleet cap first; native 1M, KV pool supports it (raise candidate) |
| max-num-seqs | — | 16 | initial; tune in settings iteration |

## Resources

- CPU 8/16; memory 48Gi/96Gi (n-gram embedding ~20.5 GB offloaded to host RAM);
  nvidia.com/gpu 2 (whole device, no gpumem); shm 16Gi.
- Sizing math: 39.7 GB FP8 GPU weights → ~20 GB/card at util 0.90 → ~43 GiB KV
  pool; ~10 KB/token fp8 KV (10 full-attn layers, 2 KV heads, head_dim 256) →
  524288 context is a small slice of the pool.

## Storage

- PVC `qwen4-35b-a3b` 80Gi RWX nfs-models; weights at `/data/model`, helper venv
  `/data/venv` (gemma-4 pattern, idempotent gates on `venv/bin` and `config.json`).
- Warm-cache condition: `/data/model/config.json` present → init skips download.

## Known quirks / watch items

- **Thinking-off mechanism (fixed 2026-12-04, settings iteration):** the qwen4 vLLM
  build **400s on conflicting thinking params** — `chat_template_kwargs.enable_thinking=false`
  combined with any real `reasoning_effort` (low/high/xhigh) →
  `"conflicting Qwen4 thinking settings"`. The gateway's Anthropic think-OFF path
  sends exactly that combination when max_tokens ≥ 4096 (below that the THINK_MIN_BUDGET
  auto-off masks it). **Card fix: `off` = `{"reasoning_effort": "none"}`** (NOT
  chat_template_kwargs) — engine-verified: `reasoning_effort: "none"` alone disables
  thinking cleanly (200, rc_len 0). Note the engine rejects the literal string
  `"off"` as an effort value — the off value is `"none"`. Residual edge (documented,
  not battery-relevant): a client manually sending raw
  `chat_template_kwargs.enable_thinking=false` with no effort still 400s, because the
  gateway's `on`-injection adds the default effort alongside it — clients should use
  `reasoning_effort`, not raw chat_template_kwargs.
- **First boot clean on SM89** (2026-12-04, rack16-11): no kernel asserts; only benign
  warnings (SymmMem communicator N/A on capability 8.9 → NCCL; FlashInfer all-reduce
  disabled at world_size 2 — we run NCCL via --disable-custom-all-reduce anyway).
- **tiktoken**: loads via the Rust frontend (`riptoken` from /data/model/tiktoken.model)
  — no ImportError; tokenizer_mode defaults to 'qwen4'.
- `VLLM_USE_RUST_FRONTEND=1` works (recipe default; the Rust frontend serves the API —
  its logs show `enable_auto_tool_choice` is ignored there, but tool calls work through
  the engine regardless).
- Model may skip thinking on simple tasks even at non-off efforts (documented).
- `reasoning_effort` values none/low/high/xhigh — **no medium**; gateway aliases
  medium→high, max→xhigh. Measured distinct rc_len at temp 0: low=47 / high=597 /
  xhigh=699 (sqrt-2 proof prompt).
- Vision quirk: the 1x1 red-pixel PNG is described as "pink" (fleet batteries assert
  non-empty content, not the color).
- Video input not battery-tested (no inline fixture); same path as qwen38-27b.
- Lower effort can INCREASE total tokens on agentic multi-turn tasks (retries) —
  card note.

## Deploy / update steps

1. `kubectl apply -f models/qwen4-35b-a3b/pvc.yaml`
2. `kubectl apply -f models/qwen4-35b-a3b/inferenceservice.yaml`
3. `kubectl apply -f models/qwen4-35b-a3b/details.yaml`
4. Update = edit source → `kubectl delete isvc qwen4-35b-a3b` → wait pods +
   revisions clear → re-apply (never patch, never delete PVC).

## Validation checks

- [ ] first boot: engine init on SM89, KV pool size line, weights/rank, offload msg
- [ ] wake from zero (503+ETA → 200)
- [ ] battery: only PASS/EXP (embed-guard 404 = fleet artifact)
- [ ] thinking off/low/high/xhigh distinct; OFF strips + caps
- [ ] tools (qwen4 parser) OAI + ANT
- [ ] vision single + multi image; 32 accepted / 33 rejected
- [ ] ~200k-token context probe
- [ ] 8-way burst + sustained 20-mix, no OOM/EngineDead
- [ ] clean delete + redeploy from repo files, battery re-passes
- [ ] no secret values in manifests
