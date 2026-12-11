"""prelude-base comprehensive gateway test.

OpenEuroLLM Prelude 9B BASE model (dense Qwen3 arch, bf16, TP1 HAMi slice, vLLM
v0.34.0 digest-pinned). COMPLETIONS-ONLY: no chat template, no safety filtering —
the model continues text. Chat requests must be rejected with 400 (gateway gates
completions-type models out of the chat handler).

Completions battery (progen2 pattern, hardened to current standards): wake +
continuations + determinism + limits + streaming + guardrails + workload.

Run externally via the public edge + Tyk auth (preferred):
  GW_URL=https://<aleph-host> TYK_KEY=<key> MODEL=prelude-base python3 models/prelude-base/test.py

Run keyless in-pod (legacy, no auth needed):
  cat models/prelude-base/test.py | \
      kubectl exec -i -n models deploy/model-gateway -c gateway -- python3 -
"""
import httpx, json, os, time

G = os.environ.get("GW_URL", "http://localhost:8080")
_KEY = os.environ.get("TYK_KEY")
_HEADERS = {"Authorization": f"Bearer {_KEY}"} if _KEY else {}
_VERIFY = os.environ.get("GW_INSECURE", "").lower() not in ("1", "true", "yes", "on")
MODEL = os.environ.get("MODEL", "prelude-base")
results = []


def req(method, path, body=None, timeout=300, stream=False):
    if stream:
        return httpx.stream(method, f"{G}{path}", json=body, timeout=timeout, headers=_HEADERS, verify=_VERIFY)
    return httpx.request(method, f"{G}{path}", json=body, timeout=timeout, headers=_HEADERS, verify=_VERIFY)


def record(icon, status, name, detail):
    results.append((icon, status, name, detail))
    print(f"[{icon}] {status} | {name}: {detail}", flush=True)


def comp(body, timeout=300):
    r = req("POST", "/v1/completions", body, timeout=timeout)
    d = r.json() if r.status_code == 200 else {}
    return r, d, (d.get("choices") or [{}])[0].get("text", "")


def safe(t, n=60):
    return (t[:n] + "…") if len(t) > n else t


def filler_words(n_tokens):
    base = ("alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi "
            "omicron pi rho sigma tau upsilon phi chi psi omega ")
    return base * (int(n_tokens * 1.4 / len(base.split())) + 1)


# ── 1. WAKE (retry through cold-start 503) + basic continuation ───────────────
def wake():
    body = {"model": MODEL, "prompt": "Il était une fois", "max_tokens": 30, "temperature": 0}
    for attempt in range(84):
        r, d, t = comp(body)
        if r.status_code == 200:
            record("PASS", 200, "WAKE + completion", f"attempts={attempt+1} out={safe(t,40)!r}")
            return
        if r.status_code == 503:
            time.sleep(5); continue
        record("FAIL", r.status_code, "WAKE + completion", f"unexpected status body={r.text[:80]}")
        return
    record("FAIL", 503, "WAKE + completion", "timed out waiting for warm model")


# ── Completions feature battery ────────────────────────────────────────────────
def continuation_coherent():
    # the model card's own example prompt — a base model must produce a plausible
    # French continuation, not an error or an empty string
    r, d, t = comp({"model": MODEL, "prompt": "Il était une fois, dans un petit village", "max_tokens": 50, "temperature": 0})
    ok = r.status_code == 200 and len(t.strip()) > 5
    record("PASS" if ok else "FAIL", r.status_code, "basic continuation (French)",
           f"out={safe(t,60)!r}")

def temp0_deterministic():
    body = {"model": MODEL, "prompt": "The theory of general relativity states that", "max_tokens": 40, "temperature": 0}
    _, _, t1 = comp(body)
    _, _, t2 = comp(body)
    ok = t1 and t1 == t2
    record("PASS" if ok else "FAIL", 0, "temp=0 deterministic", f"identical={t1 == t2} len={len(t1)}")

def sampling_params():
    r, d, t = comp({"model": MODEL, "prompt": "Once upon a time", "max_tokens": 30,
                    "temperature": 1.0, "top_p": 0.95, "top_k": 20})
    record("PASS" if r.status_code == 200 else "FAIL", r.status_code,
           "temp+top_p+top_k accepted", safe(t, 40))

def stop_seq():
    r, d, t = comp({"model": MODEL, "prompt": "Count: 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12",
                    "max_tokens": 60, "temperature": 0, "stop": ["6"]})
    fin = (d.get("choices") or [{}])[0].get("finish_reason")
    ok = r.status_code == 200 and fin == "stop"
    record("PASS" if ok else "FAIL", r.status_code, "stop sequences", f"finish={fin} out={safe(t,40)!r}")

def truncation():
    r, d, t = comp({"model": MODEL, "prompt": "Tell me a very long story.", "max_tokens": 5, "temperature": 0})
    fin = (d.get("choices") or [{}])[0].get("finish_reason")
    ct = (d.get("usage") or {}).get("completion_tokens", 0)
    ok = r.status_code == 200 and fin == "length" and ct <= 8
    record("PASS" if ok else "FAIL", r.status_code, "truncation max_tokens=5",
           f"finish={fin} completion_tokens={ct}")

def max_tokens_cap():
    r, d, t = comp({"model": MODEL, "prompt": "Say hi", "max_tokens": 8192, "temperature": 0})
    record("PASS" if r.status_code == 200 else "FAIL", r.status_code,
           "max_tokens=8192 accepted", safe(t, 30))

def usage_echo():
    r, d, t = comp({"model": MODEL, "prompt": "hi", "max_tokens": 10, "temperature": 0})
    u = d.get("usage", {})
    ok = u.get("prompt_tokens") and MODEL in (d.get("model") or "") and d.get("object") == "text_completion"
    record("PASS" if ok else "FAIL", r.status_code, "usage + model echo",
           f"prompt={u.get('prompt_tokens')} completion={u.get('completion_tokens')} model={d.get('model')!r} object={d.get('object')!r}")

def stream():
    # The gateway's completions catch-all is buffered (documented): stream=true
    # returns a single normal JSON response, not SSE. Verify that contract.
    r, d, t = comp({"model": MODEL, "prompt": "Count from 1 to 10:",
                    "max_tokens": 40, "temperature": 0, "stream": True})
    ok = r.status_code == 200 and t
    record("PASS" if ok else "FAIL", r.status_code,
           "stream=true -> buffered JSON (gateway catch-all)", safe(t, 40))

def long_prompt():
    r, d, t = comp({"model": MODEL, "prompt": filler_words(8000) + "\n\nContinue this list with two more Greek letter names:",
                    "max_tokens": 60, "temperature": 0}, timeout=600)
    u = d.get("usage", {})
    ok = r.status_code == 200 and u.get("prompt_tokens", 0) > 6000
    record("PASS" if ok else "FAIL", r.status_code, "~8k-token prompt",
           f"prompt_tokens={u.get('prompt_tokens')} out={safe(t,40)!r}")


# ── Escalating context probes ─────────────────────────────────────────────────
# A configured 256K limit does not establish quality at every length. These probes
# ASSERT capacity (request accepted at each length, correct token accounting) and
# REPORT retrieval quality (ALEPH marker recall at start/middle/end) as a measured
# property of the model — recall degradation beyond the 4K training length is a
# documented model limitation (measured 2026-12-04: start-marker only at ~32K,
# none at 64K+), not a deployment defect.
CTX_MARKERS = ["ALEPH_START_739241", "ALEPH_MIDDLE_582613", "ALEPH_END_946827"]

def _ctx_prompt(n_words):
    half = n_words // 2
    return ("Remember the three ALEPH markers in this text.\n" + CTX_MARKERS[0] + "\n"
            + " filler" * half + "\n" + CTX_MARKERS[1] + "\n"
            + " filler" * (n_words - half) + "\n" + CTX_MARKERS[2]
            + "\nReturn the three ALEPH markers, in their original order, and nothing else.")

def _ctx_probe(name, n_words, min_tokens, timeout=900):
    r, d, t = comp({"model": MODEL, "prompt": _ctx_prompt(n_words),
                    "max_tokens": 256, "temperature": 0}, timeout=timeout)
    u = d.get("usage", {})
    recall = [mk in t for mk in CTX_MARKERS]
    ok = r.status_code == 200 and u.get("prompt_tokens", 0) > min_tokens
    record("PASS" if ok else "FAIL", r.status_code, f"context capacity {name}",
           f"prompt_tokens={u.get('prompt_tokens')} recall={sum(recall)}/3 (reported quality, not asserted) out={safe(t,50)!r}")

def ctx_probe_32k():  _ctx_probe("~32k tokens", 24000, 20000)
def ctx_probe_64k():  _ctx_probe("~64k tokens", 49000, 40000)
def ctx_probe_128k(): _ctx_probe("~128k tokens", 98000, 80000)
def ctx_probe_256k(): _ctx_probe("~256k near-boundary", 195000, 180000, timeout=1200)

# ── Guardrails ────────────────────────────────────────────────────────────────
def guard_chat():
    r = req("POST", "/v1/chat/completions", {"model": MODEL,
            "messages": [{"role": "user", "content": "hello"}]})
    record("EXP" if r.status_code == 400 else "FAIL", r.status_code, "Guard: chat rejected",
           str(r.json().get("error", ""))[:60])

def guard_badmodel():
    r = req("POST", "/v1/completions", {"model": "fake-xyz", "prompt": "test"})
    record("EXP" if r.status_code == 404 else "FAIL", r.status_code, "Guard: bad model",
           str(r.json().get("error", ""))[:50])

def catalog():
    r = req("GET", "/v1/models?all=true")
    m = next((x for x in r.json().get("data", []) if x["id"] == MODEL), None)
    ok = m and m.get("type") == "completions"
    record("PASS" if ok else "FAIL", r.status_code, "Catalog entry (?all=true)",
           f"type={m.get('type') if m else 'not-listed'} ctx={m.get('context_window') if m else '-'}")
    r2 = req("GET", "/v1/models")
    listed = any(x["id"] == MODEL for x in r2.json().get("data", []))
    record("EXP" if not listed else "FAIL", r2.status_code,
           "Not in default chat list (completions type)", f"listed={listed}")

# ── Workload ──────────────────────────────────────────────────────────────────
def burst():
    import concurrent.futures as cf
    bodies = [{"model": MODEL, "prompt": filler_words(2000) + f"\n\nContinue passage {i}:",
               "max_tokens": 60, "temperature": 0} for i in range(8)]
    t0 = time.time()
    with cf.ThreadPoolExecutor(max_workers=8) as ex:
        codes = list(ex.map(lambda b: comp(b, timeout=600)[0].status_code, bodies))
    dt = time.time() - t0
    ok = all(c == 200 for c in codes)
    record("PASS" if ok else "FAIL", 200 if ok else 500, "burst 8x ~2k-token prompts",
           f"codes={codes} wall={dt:.1f}s")

def sustained():
    bad = []
    for i in range(20):
        n = [30, 500, 2000, 100][i % 4]
        r, d, t = comp({"model": MODEL, "prompt": filler_words(n) + f" Continue with the number {i}:",
                        "max_tokens": 30, "temperature": 0})
        if r.status_code != 200 or not t:
            bad.append((i, n, r.status_code))
    record("PASS" if not bad else "FAIL", 0, "sustained mix x20", f"{20-len(bad)}/20 ok bad={bad}")

def health_after():
    r = req("GET", "/v1/models", timeout=30)
    r2, d, t = comp({"model": MODEL, "prompt": "final ping", "max_tokens": 10, "temperature": 0})
    ok = r.status_code == 200 and r2.status_code == 200 and t
    record("PASS" if ok else "FAIL", 0, "engine alive after stress",
           f"models={r.status_code} completion={r2.status_code}")


# ── run ───────────────────────────────────────────────────────────────────────
print("=" * 66, flush=True); print(f"{MODEL} completions gateway test (base model)", flush=True)
print("=" * 66, flush=True)
for t in [wake, continuation_coherent, temp0_deterministic, sampling_params, stop_seq,
          truncation, max_tokens_cap, usage_echo, stream, long_prompt,
          ctx_probe_32k, ctx_probe_64k, ctx_probe_128k, ctx_probe_256k,
          guard_chat, guard_badmodel, catalog, burst, sustained, health_after]:
    try:
        t()
    except Exception as e:
        record("ERR", 0, t.__name__, str(e)[:120])

p = sum(1 for x in results if x[0] == "PASS")
e = sum(1 for x in results if x[0] == "EXP")
f = sum(1 for x in results if x[0] in ("FAIL", "ERR"))
s = sum(1 for x in results if x[0] == "SKIP")
print(f"\n{'=' * 66}\nResults: {p} passed, {e} expected, {f} failed/err, {s} skipped of {len(results)}",
      flush=True)
raise SystemExit(1 if f else 0)
