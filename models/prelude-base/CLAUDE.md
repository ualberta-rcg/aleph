# prelude-base Notes

## Purpose

OpenEuroLLM Prelude 9B BASE model on Aleph (operator order 2026-12-04,
scale-to-zero). First Qwen3-architecture *base* model on the fleet;
completions-only. An instruct variant ("prelude-instruct") is WIP upstream —
swap candidate when it ships.

## Research (2026-12-04)

- HF card: https://huggingface.co/openeurollm/prelude-base (Apache-2.0, ungated,
  EU Digital Europe Programme grant 101195233). 9B dense bf16, ~10T tokens,
  35 languages. Trained at 4K ctx, "trained to enable content extension from 4k
  to 256k tokens". Completions-only (card directs /v1/completions; no chat
  template). transformers>=5 (or >=4.51 + sentencepiece + protobuf).
- config.json: `Qwen3ForCausalLM` / `model_type: qwen3` — plain Qwen3 arch
  (supported by vLLM since 0.20.x). max_position_embeddings **262144**,
  rope_theta 20M, no rope_scaling. 36 layers, hidden 4096, GQA 32 Q / 8 KV
  heads, head_dim 128, vocab 262,145, untied embeddings, bf16.
- **vLLM version**: the card requires **>=0.33.0** — the fleet tag v0.32.0 is
  below it. Chosen: `vllm/vllm-openai:v0.34.0@sha256:20fdb089454afbb324efa4110a2c025ff7b27cc1a086e07aa580b18df8ad1ce1`
  (newest numbered release, 2026-11-16; specific + digest-pinned per operator
  rule — never `latest`). Arch needs no trust-remote-code. Fallback if the
  tokenizer still complains: the qwen4 digest image (newer than 0.34).

## Runtime

- Image: `vllm/vllm-openai:v0.34.0@sha256:20fdb089…`
- Entry: `vllm serve /data/model --served-model-name=prelude-base --port=8080
  --max-model-len=262144 --dtype=bfloat16 --kv-cache-dtype=fp8
  --gpu-memory-utilization=0.90 --max-num-seqs=8 --enable-prefix-caching`
  (no parsers, no trust-remote-code, no YaRN/rope overrides)
- Env: HF_HUB_OFFLINE=1, VLLM_WORKER_MULTIPROC_METHOD=spawn, OMP_NUM_THREADS=1

## Decisions

| Setting | Choice | Why |
|---|---|---|
| GPU | TP1 **whole device** (gpu 1, no gpumem) | Operator order: "more context; whole GPU if it helps". Weights (18.4 GB) fit a slice, but the full-256K KV pool needs the card |
| max-model-len | **262144 (full native)** | Published config (verified + init-verified); RoPE preserved, **no YaRN**, no theta from old checkpoints (upstream instruction) |
| KV dtype | **fp8** | 144 KiB/tok bf16 → only ~147K pool; fp8 → 72 KiB/tok → ~293K pool = full 256K + margin. Fleet-proven (qwen38/gemma-4-31b/qwen4) |
| Revision | pinned `e0166e2f7bfdf83eec5c46f8004dd65c30003bb8` | Operator instruction: pin + verify staged config (init container asserts Qwen3ForCausalLM / 262144 / theta 20M / rope_scaling null / bf16) |
| Card type | `completions` | No chat template; gateway rejects chat→completions models with 400 (tested as EXP) |
| defaults | `{}` (none) | `defaults.completions` is NOT consumed by the gateway (documented inert); runtime defaults + input_map documentation instead |
| Parsers | none | Base model — no reasoning/tool parsers |
| Context quality | battery probes at ~8k/32k/64k/128k/~256k | Operator instruction: "a configured 256K limit does not establish quality at every length" — ALEPH marker recall at each length |

## Resources

- CPU 4/8; memory 16/32Gi; gpu 1 + gpumem 32768 (requests = limits).

## Storage

- PVC `prelude-base` 40Gi RWX nfs-models; weights `/data/model` (gated on
  config.json), helper venv `/data/venv`. Warm-cache: config.json present.

## Known quirks / watch items

- **Measured retrieval-quality curve (2026-12-04 battery)**: ALEPH marker recall
  1/3 (start only) at ~32k prompt, **0/3 at 64k+** — requests all succeed with
  correct accounting. The 262,144 context is capacity, not recall quality (model
  trained at 4K). Documented in card + README; battery probes assert capacity and
  REPORT recall.
- **Gateway completions catch-all is buffered**: stream=true returns a single JSON
  (no SSE) — card sets `no_stream: true`; battery checks the buffered contract.
  The catch-all also does not attach the `resources` telemetry block (chat-path
  feature only) — don't test for it on completions models.
- **Chat → 400** comes from upstream vLLM (no chat template: "As of transformers
  v4.44, default chat template..."), passed through by the gateway — still a clean
  400 guard.
- **Wake after ISVC delete/recreate**: the gateway's internal wake went stale
  (held "spinning up" 503 for ~25 min, Knative never activated, 0 desired
  replicas). Fix: direct activation poke at the knative-local-gateway ClusterIP
  with `Host: <isvc>-predictor.models.svc` — pod created immediately. Watch for
  this on any quick delete/recreate cycle.
- **Stuck Terminating pod** when deleted mid-image-pull: drained on its own after
  ~8 min (runtime cancelling the pull); no force-delete needed. Deployment and
  revisions had already cleared — only the pod object lingered.
- **Base model**: no refusal behavior, no safety filtering — "will simply
  continue the text". Card + README carry the warning prose.
- Strongest in English; weaker in low-resource languages; hallucination-prone.
- Cold start (cached): ~4 min to Ready; init config-verification passes in
  seconds when weights are staged.
- Untested: the 2 community quantizations.

## Deploy / update steps

1. `kubectl apply -f models/prelude-base/pvc.yaml`
2. `kubectl apply -f models/prelude-base/inferenceservice.yaml`
3. `kubectl apply -f models/prelude-base/details.yaml`
4. Update = edit source → delete ISVC → wait pods + revisions clear → re-apply.

## Validation checks

- [x] first boot: tokenizer loads on v0.34.0, KV pool line, weights ~18.4 GiB
- [x] wake from zero (503+ETA → 200)
- [x] battery: only PASS/EXP (chat → 400 EXP; not in default /v1/models EXP)
- [x] French continuation coherent; temp-0 deterministic
- [x] burst + sustained, no OOM/EngineDead in pod logs
- [x] clean delete + redeploy from repo files, battery re-passes
- [x] no secret values in manifests
