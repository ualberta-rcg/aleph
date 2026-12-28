# gpt-oss-120b — Model Context

Large OpenAI reasoning model (117B MoE, MXFP4). Served by vLLM across 2× L40S (tensor-parallel 2). The cluster's flagship reasoning model and the **reference exemplar** for a working managed-thinking model (correct card + full feature verification).

## Serving
- Image `vllm/vllm-openai:v0.34.0@sha256:20fdb089454afbb324efa4110a2c025ff7b27cc1a086e07aa580b18df8ad1ce1` (upgraded 2026-12-28 from `v0.20.2`), **TP2**, `--reasoning-parser openai_gptoss --tool-call-parser openai --enable-auto-tool-choice`, `--max-model-len 131072`, `--kv-cache-dtype fp8`, `--gpu-memory-utilization 0.88`, `--max-num-seqs 16`, `--max-num-batched-tokens 8192`, `--enable-prefix-caching`, `--disable-custom-all-reduce`, `HF_HUB_OFFLINE=1`, `OMP_NUM_THREADS=1`, `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`, `livenessProbe 15s×2`.
- Whole-device GPUs (`nvidia.com/gpu: "2"`, **no `gpumem`**) — requesting `gpumem` would trigger HAMi vGPU mode and break multi-GPU P2P. `--disable-custom-all-reduce` because L40S TP≥2 is PCIe/CPU topology (no NVLink P2P); `PYNCCL` fallback is correct + fast.
- Attention backend left **auto** (`TRITON_ATTN` + `MARLIN Mxfp4 MoE` auto-selected on SM89). Both `--kv-cache-dtype fp8` and `--enable-prefix-caching` (which hit `vllm#31422` on `v0.20.2`) verified clean on `v0.34.0` TP2 via repeated-prompt regression check and live 15–17% prefix cache hit rate.
- Weights ~60 GB on PVC `gpt-oss-120b` at `/data`; shared memory 16 Gi. Always-on: `minReplicas: 1`, `maxReplicas: 1` (capped 2026-12-28 by operator order to preserve fleet GPU headroom).

## Gateway integration
- Card `details.yaml`: Template A, `schema_version: 2`, thinking `mode: effort`. Listed in `DETAILS-TEMPLATE-LLM.md` as the "Complex (tools+vision)" exemplar.
- **Managed thinking** — ON exposes the **`reasoning`** field (Anthropic: `thinking` block); OFF (`reasoning_effort: none`) strips it + caps `max_tokens` to `off_max_tokens` (2048). `behavior.strips_thinking: false`.
- vLLM v0.20.2 emits reasoning in **`reasoning`** (not `reasoning_content`) — the gateway reads either.

## Deploy / test
```bash
kubectl apply -f models/gpt-oss-120b/      # details.yaml + inferenceservice.yaml + pvc.yaml
# run the 33-check battery inside the gateway pod:
cat models/gpt-oss-120b/test.py | kubectl exec -i -n models deploy/model-gateway -c gateway -- python3 -
```
Last result (2026-12-28, vLLM `v0.34.0`, clean delete+reapply on 2× L40S): **35 PASS / 3 EXP / 0 FAIL / 0 SKIP of 38** (in-pod keyless) — wake, OpenAI/Anthropic features, thinking on/off/budget/stream, harmony tools, `/v1/completions` `prompt_logprobs`, TP2 prefix-cache repeat (`vllm#31422` fixed), 8×2 burst `16/0`, recovery, meta-tasks, guardrails. Startup: `TRITON_ATTN` + `MARLIN Mxfp4 MoE` + `PYNCCL`, weights `114.32 s`, `2.95 GiB`/GPU fp8 KV → **`305,436` tokens (`2.33×` @ 131K)**, engine init `45.29 s` (`torch.compile` `17.79 s`), 0 OOMs, 0 restarts; live throughput measured ~`1,136` prompt / `633` gen tok/s at 16 running reqs / 20.4% KV.

## Notes
- gpt-oss always reasons internally — "off" = lowest effort (`low`) + stripped/capped output, not true no-reasoning.
- High effort is token-voracious: give adequate `max_tokens` or the answer comes back empty (all budget spent on reasoning).
- Scheduling: TP2 takes 2 whole GPUs — cannot run alongside another whole-GPU model on the same 4-GPU node.
