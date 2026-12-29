# Qwen4-35B-A3B-abliterated

SC117 abliterated (reduced-refusal) **UD-Q4_K_M** GGUF quantization of **Qwen4-35B-A3B** (35B total / 3B active MoE, hybrid Gated DeltaNet + Qwen Sparse Attention, 20B per-layer n-gram table, `mmproj-BF16.gguf` image vision projector). Served on **1× whole L40S (48 GB)** via official `llama.cpp` (`llama-server`), always-on (`minReplicas: 1`, `maxReplicas: 1`), exposed under public ID **`Qwen4-35B-A3B-abliterated`**.

> Independent research variant with altered refusal behavior (Apache-2.0). Review outputs before relying on them.

## Serving Config

| Setting | Value |
|---|---|
| Public ID / K8s Name | `Qwen4-35B-A3B-abliterated` / `qwen4-35b-a3b-abliterated` |
| Source | [SC117/Qwen4-35B-A3B-abliterated-UD-GGUF](https://huggingface.co/SC117/Qwen4-35B-A3B-abliterated-UD-GGUF) (`UD-Q4_K_M`, 35.18 GB + `mmproj-BF16.gguf` 0.90 GB) |
| Engine | `ghcr.io/ggml-org/llama.cpp:server-cuda@sha256:10d74142ccd8580406e68b1da47d449abec619627e80fb1cce10fc75734fdc3a` |
| GPU Layout | 1× whole L40S (`nvidia.com/gpu: "1"`, no HAMi `gpumem`), 32Gi/64Gi RAM |
| Context / Output | `524,288` ctx (512K, `--kv-unified`, `q8_0` KV, `--parallel 4`) / `131,072` max completion |
| Speculative Decode | Native MTP (`--spec-type draft-mtp --spec-draft-n-max 3`, ~`121–233` gen tok/s) |
| Scaling | Always-on (`minReplicas: 1`, `maxReplicas: 1`, `scaleTarget: 4`) |

## Files

| File | Purpose |
|---|---|
| `pvc.yaml` | `60Gi` RWX `nfs-models` PVC (`qwen4-35b-a3b-abliterated`) |
| `inferenceservice.yaml` | KServe InferenceService (selective 3-file HF download + SHA256 verify + `llama-server`) |
| `details.yaml` | Gateway v2 model card (`qwen4-35b-a3b-abliterated-details`, `id: "Qwen4-35B-A3B-abliterated"`) |
| `test.py` | Full gateway battery (OpenAI + Anthropic, vision, tools, thinking ON/OFF, load & recovery) |
| `README.md` | Deployment guide and dated validation results |
| `CLAUDE.md` | Research findings, runtime decisions, and measured metrics |

## Deploy

Apply each file separately:

```bash
kubectl apply -f models/qwen4-35b-a3b-abliterated/pvc.yaml
kubectl apply -f models/qwen4-35b-a3b-abliterated/inferenceservice.yaml
kubectl apply -f models/qwen4-35b-a3b-abliterated/details.yaml
```

## Testing

```bash
GW_URL=https://inference.vulcan.alliancecan.ca TYK_KEY="$TYK_KEY" \
  MODEL=Qwen4-35B-A3B-abliterated python3 models/qwen4-35b-a3b-abliterated/test.py
```

### Validation (2026-12-29)
- **Pass 1 + strict clean-redeploy proof (ISVC + card deleted, 0 pods & 0 revisions verified, PVC preserved, reapplied from repo files, re-tested):** **29 PASS / 1 EXP / 0 FAIL / 0 SKIP of 30** both runs (in-pod keyless; authenticated public-edge run relies on operator credentials).
- **Measured (1× L40S 48 GB, `llama.cpp` `b13741`):**
  - First-time staging (~36.1 GB across 2 `UD-Q4_K_M` shards + `mmproj-BF16.gguf` + SHA256 verification): ~`3 min`; cached cold boot: **`49 s`**.
  - VRAM at full **512K (`524,288`) context**, `--parallel 4`, `q8_0` unified KV, `mmproj-BF16.gguf`, and MTP (`n=3`): **`33,909 MiB` / `46,068 MiB`** (`12.2 GiB` free headroom; `11.5 GB` PLE table stays in host RAM/mmap).
  - Decode speed with MTP: **`121–233` tok/s** (`0.50–1.00` draft acceptance, `2.5–4.0` mean len; up from ~`78` tok/s without MTP); `8,838`-token prefill `2.0 s` → prefix-cache repeat `0.2 s`; 4×2 burst `8/8` in `1.1 s`; **0 OOMs, 0 restarts**.
