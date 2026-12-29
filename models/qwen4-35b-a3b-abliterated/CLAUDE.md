# Qwen4-35B-A3B-abliterated — Model Context

## Identity & Naming
- **Public gateway card `id`**: `Qwen4-35B-A3B-abliterated` (exact mixed-case requested by operator; lookup is case-sensitive in `gateway/app/gateway.py`)
- **K8s DNS-1123 name** (dir, ISVC, PVC, `routing.k8s_name`): `qwen4-35b-a3b-abliterated`
- **Source**: `SC117/Qwen4-35B-A3B-abliterated-UD-GGUF` (Apache-2.0; base `Qwen/Qwen4-35B-A3B` → `unsloth/Qwen4-35B-A3B-GGUF` → SC117 abliterated)
- **Quant**: `UD-Q4_K_M` (2-shard GGUF: `00001-of-00002` 23.7 GB core+MTP + `00002-of-00002` 11.5 GB PLE/Engram n-gram table) + `mmproj-BF16.gguf` (0.90 GB image vision projector)

## Engine Decision (2026-12-29)
- **vLLM `v0.34.0` rejected for GGUF**: verified directly inside live `v0.34.0` that `gguf.MODEL_ARCH` stops at `QWEN35MOE` (no `QWEN4`/`QWEN4EXP` GGUF support and no 2-shard PLE GGUF loader).
- **Chosen runtime**: official digest-pinned `ghcr.io/ggml-org/llama.cpp:server-cuda@sha256:10d74142ccd8580406e68b1da47d449abec619627e80fb1cce10fc75734fdc3a` (CUDA 12.8 — compatible with cluster CUDA 13.2 drivers; `:server-cuda13` requires CUDA 13.5+).
- **1× L40S (48 GB) fit**: core weights (~23.7 GB) + `mmproj-BF16` (~0.90 GB) live in VRAM; 11.5 GB PLE table stays in host RAM/mmap, leaving ~22 GB VRAM for 262K KV cache (`q8_0` KV, `--kv-unified`, `-fa on`).

## Settings Iteration & Measured Startup (2026-12-29)
- **Image build verified:** `llama.cpp` `1.2.0-dev (build 13741, commit 96585a55b)` — native `qwen4exp`, `--load-mode`/`--lazy-mode`, and `--spec-type draft-mtp`.
- **Iteration 1 (262K ctx, `--parallel 2`, no MTP, `off: enable_thinking=false`):**
  - Booted cleanly in ~5 s (post-staging); VRAM **`28,037 MiB` / `46,068 MiB`** (`18.0 GiB` free!); decode ~`75–78` tok/s; battery 27/1/1 — single FAIL was `ANT think OFF` (`max_tokens=4096`) hitting Jinja `Conflicting thinking settings: enable_thinking=false with reasoning_effort=high` (HTTP 500) because the gateway's Anthropic off-path combined `off` with default `reasoning_effort`.
  - Direct probe confirmed `llama-server` accepts `"reasoning_effort": "none"` (and `"off"`) cleanly with `rc_len=0`, and real distinct effort lengths `low=76 / high=279–333 / xhigh=279–357`.
- **Iteration 2 (final — 512K ctx, `--parallel 4`, `--spec-type draft-mtp --spec-draft-n-max 3`, `off: {"reasoning_effort": "none"}`):**
  - VRAM **`33,909 MiB` / `46,068 MiB`** (`12.2 GiB` free headroom); cached boot **`49 s`** (`3/3 Running`).
  - MTP decode jumped to **`121–233` tok/s** (`0.50–1.00` draft acceptance, `2.5–4.0` mean len).
  - **Pass 1:** `29 PASS / 1 EXP / 0 FAIL / 0 SKIP of 30`.
  - **Clean-redeploy proof (ISVC + card deleted, 0 pods & 0 revisions verified, PVC preserved, reapplied from repo):** **Pass 2: `29 PASS / 1 EXP / 0 FAIL / 0 SKIP of 30`**, 0 OOMs, 0 restarts.
