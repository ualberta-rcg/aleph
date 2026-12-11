# prelude-base

OpenEuroLLM **Prelude 9B Base** — the first model of the EU-funded OpenEuroLLM
family (Digital Europe Programme, grant 101195233). Dense 9B decoder (Qwen3
architecture: 36 layers, hidden 4096, GQA 32/8, vocab 262,145, untied embeddings),
bf16, pretrained on ~10T tokens across 35 languages (80% English/math/code).
Apache-2.0, ungated, fully open training logs/checkpoints.

**BASE / pretrained — not instruct, not safety-filtered.** Given any prompt it
"will simply continue the text". Intended as a fine-tuning/research foundation,
not a chatbot. Completions-only API.

## Purpose and supported API

- Public ID / ISVC / PVC: `prelude-base` · card ConfigMap `prelude-base-details`
- **Completions only**: `POST /v1/completions` with `{model, prompt, max_tokens,
  temperature, ...}` — OpenAI text-completion shape. Chat requests are rejected
  with 400 (gateway gates completions-type models out of the chat handler).
- Limits: **context 262,144 (full native)**, max output 8192.

## Deploy and use

```bash
# via a control-plane admin shell, each file its own apply:
kubectl apply -f models/prelude-base/pvc.yaml
kubectl apply -f models/prelude-base/inferenceservice.yaml
kubectl apply -f models/prelude-base/details.yaml

# test (public edge preferred; in-pod keyless also works):
GW_URL=https://<aleph-host> TYK_KEY=<key> MODEL=prelude-base \
  python3 models/prelude-base/test.py
```

Updates: edit source, `kubectl delete isvc prelude-base -n models`, wait for old
pods AND revisions to clear, re-apply. Never patch the spec; never delete the PVC.

Example:

```bash
curl -s "$GW_URL/v1/completions" -H "Authorization: Bearer $TYK_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"model":"prelude-base","prompt":"Il était une fois","max_tokens":50,"temperature":0}'
```

## Tested configuration

- Image: `vllm/vllm-openai:v0.34.0@sha256:20fdb089454afbb324efa4110a2c025ff7b27cc1a086e07aa580b18df8ad1ce1`
  — the HF card requires vLLM ≥0.33.0 (fleet tag v0.32.0 is below; operator rule
  allows a specific newer pinned version). Arch is plain `Qwen3ForCausalLM`.
- Model revision pinned: `e0166e2f7bfdf83eec5c46f8004dd65c30003bb8` (init verifies
  the staged config: Qwen3ForCausalLM, 262144, rope_theta 20M, rope_scaling null,
  bf16 — published RoPE preserved, **no YaRN**).
- **TP1 whole L40S** (no gpumem — the full-context KV budget needs the card) with
  **fp8 KV**: 18.4 GB weights + ~20.6 GiB KV room → **~293K-token pool = full
  262,144 context with margin** (bf16 KV would cap at ~147K). fp8 KV is
  fleet-proven (qwen38-27b, gemma-4-31b, qwen4-35b-a3b).
- `--max-model-len 262144 --kv-cache-dtype fp8 --max-num-seqs 8
  --gpu-memory-utilization 0.90 --enable-prefix-caching --dtype bfloat16`.
- Scale-to-zero (operator order 2026-12-04): min 0 / max 1, idle 15m.
- Resources: cpu 4/8, memory 16/32Gi, 1 whole GPU.

## Files

| File | Purpose |
|---|---|
| `pvc.yaml` | 40Gi RWX `nfs-models` claim (~19 GB bf16 checkpoint + venv) |
| `inferenceservice.yaml` | ISVC: initContainer staging + vLLM v0.34.0 serve config |
| `details.yaml` | Gateway card (completions type) |
| `test.py` | Completions battery: wake, continuations, limits, guards, workload |
| `README.md` / `CLAUDE.md` | This file; research + decisions + quirks |

## Verify at startup

Pod log lines to record: `GPU KV cache size` (expect ~290K tokens fp8 on the whole
card), weights GiB (~18.4), engine-init time, and that the Qwen3 tokenizer loads
(the card's ≥0.33 vLLM floor). Cold start (cached): ~3–5 min.

## Validation and limitations

2026-12-04: deployed + battery **18 PASS / 3 EXP / 0 FAIL / 0 SKIP of 21** (in-pod
keyless), re-passed on a clean delete + repo-file redeploy. Startup verified: weights
17.04 GiB in 31.22 s, **KV cache 296,960 tokens** (= 1.13× the 262,144 ctx), 0 OOM /
0 EngineDead / 0 restarts. **Measured context-quality
curve** (ALEPH marker recall at temp 0, markers at start/middle/end): ~8k prompt →
coherent continuation; ~32k → **1/3 (start marker only)**; ~64k / ~128k / ~256k →
**0/3**. Every request succeeds with correct token accounting — the full 262,144
context is *capacity*, but the model (trained at 4K) does not reliably retrieve
from mid-context beyond ~32K. Long-context users get room, not guaranteed recall.
Base-model caveats: no refusal behavior, no safety filtering, hallucination- and
bias-prone, strongest in English, knowledge cutoff end of 2025 — this is a
continuation engine, not an assistant. Gateway notes: the completions catch-all is
**buffered** (stream=true returns a single JSON; card sets `no_stream: true`) and
does not attach the `resources` telemetry block (chat-path feature). Public-edge
authenticated run pending (ops tooling blocked credential sourcing this session;
in-pod keyless path used).
