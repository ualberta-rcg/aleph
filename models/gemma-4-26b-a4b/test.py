"""gemma-4-26b-a4b comprehensive gateway test.

Google Gemma 4 26B A4B MoE (25.2B/3.8B active, FP8, 1x L40S, always-on min1/max4).
Toggle thinking (enable_thinking), gemma4 tool/reasoning parsers, multimodal vision.
vLLM v0.34.0 + fp8 KV + util 0.88 + max-num-batched-tokens 4096 + expandable_segments.

Run externally via the public gateway + Tyk auth (preferred):
  GW_URL=https://<aleph-host> TYK_KEY=<key> python3 models/gemma-4-26b-a4b/test.py

Run inside the gateway pod (diagnostic only, no auth needed):
  cat models/gemma-4-26b-a4b/test.py | \
      kubectl exec -i -n models deploy/model-gateway -c gateway -- python3 -
"""
import httpx, json, os, sys, time

G = os.environ.get("GW_URL", "http://localhost:8080")
_KEY = os.environ.get("TYK_KEY")
_HEADERS = {"Authorization": f"Bearer {_KEY}"} if _KEY else {}
_VERIFY = os.environ.get("GW_INSECURE", "").lower() not in ("1", "true", "yes", "on")
MODEL = os.environ.get("MODEL", "gemma-4-26b-a4b")
HARD = ("A farmer has 17 sheep. All but 9 die. How many sheep are left? "
        "Take that number, multiply by 7, then subtract 4. Show your reasoning and give the final number.")
OFF_MAX_TOKENS = 2048
# 1x1 red PNG (base64) — cluster can't fetch external URLs, so use inline data.
RED_PNG = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
results = []


def req(method, path, body=None, timeout=300, stream=False):
    if stream:
        return httpx.stream(method, f"{G}{path}", json=body, timeout=timeout, headers=_HEADERS, verify=_VERIFY)
    return httpx.request(method, f"{G}{path}", json=body, timeout=timeout, headers=_HEADERS, verify=_VERIFY)


def record(icon, status, name, detail):
    results.append((icon, status, name, detail))
    print(f"[{icon}] {status} | {name}: {detail}", flush=True)


def _rc(msg):
    return msg.get("reasoning") or msg.get("reasoning_content") or ""


def oai(body, timeout=300):
    r = req("POST", "/v1/chat/completions", body, timeout=timeout)
    d = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    m = d["choices"][0]["message"] if r.status_code == 200 and d.get("choices") else {}
    return r, d, m


def safe(m, n=60):
    c = (m or {}).get("content") or ""
    return (c[:n] + "…") if len(c) > n else c


TOOLS = [{"type": "function", "function": {
    "name": "get_weather", "description": "Get weather for a city",
    "parameters": {"type": "object", "properties": {"city": {"type": "string"}},
                   "required": ["city"]}}}]
ANT_TOOLS = [{"name": "get_weather", "description": "Get weather",
              "input_schema": {"type": "object",
                               "properties": {"city": {"type": "string"}},
                               "required": ["city"]}}]


# ── Core OpenAI surface (always-on — expects 200 directly) ───────────────────

def ready_basic():
    r, d, m = oai({"model": MODEL, "messages": [{"role": "user", "content": "Say hi"}],
                   "reasoning_effort": "none", "max_tokens": 20, "temperature": 0}, timeout=120)
    ok = r.status_code == 200 and bool(m.get("content"))
    record("PASS" if ok else "FAIL", r.status_code, "Always-on ready + OAI basic",
           f"content={safe(m, 30)!r}" if r.status_code == 200 else f"body={r.text[:100]}")


def stream():
    with req("POST", "/v1/chat/completions", {"model": MODEL,
             "messages": [{"role": "user", "content": "Count 1 to 3"}], "max_tokens": 30,
             "reasoning_effort": "none", "stream": True}, stream=True) as r:
        chunks = [l for l in r.iter_lines() if l.startswith("data:") and "DONE" not in l]
    record("PASS" if r.status_code == 200 and len(chunks) > 0 else "FAIL",
           r.status_code, "OAI streaming", f"{len(chunks)} chunks")


def temp0():
    r, d, m = oai({"model": MODEL, "messages": [{"role": "user", "content": "Capital of France? One word."}],
                   "reasoning_effort": "none", "max_tokens": 20, "temperature": 0})
    ok = r.status_code == 200 and "paris" in (m.get("content") or "").lower()
    record("PASS" if ok else "FAIL", r.status_code, "OAI temp=0 + answer", safe(m))


def temp_topk():
    r, d, m = oai({"model": MODEL, "messages": [{"role": "user", "content": "Say hello"}],
                   "reasoning_effort": "none", "max_tokens": 20, "temperature": 1.0, "top_p": 0.95, "top_k": 64})
    record("PASS" if r.status_code == 200 else "FAIL", r.status_code, "OAI temp+top_p+top_k", safe(m))


def stop_seq():
    r, d, m = oai({"model": MODEL, "messages": [{"role": "user", "content": "Continue this count: 1, 2, 3, 4,"}],
                   "reasoning_effort": "none", "max_tokens": 100, "stop": ["5"]})
    fin = d.get("choices", [{}])[0].get("finish_reason")
    ok = r.status_code == 200 and fin == "stop" and "5" not in (m.get("content") or "")
    record("PASS" if ok else "FAIL", r.status_code, "OAI stop sequences", f"finish={fin} {safe(m)}")


def system():
    r, d, m = oai({"model": MODEL, "messages": [{"role": "system", "content": "You are a pirate. Speak like a pirate."},
                   {"role": "user", "content": "Hello!"}], "reasoning_effort": "none", "max_tokens": 30})
    record("PASS" if r.status_code == 200 and m.get("content") else "FAIL", r.status_code, "OAI system prompt", safe(m))


def tools_oai():
    r, d, m = oai({"model": MODEL, "messages": [{"role": "user", "content": "Weather in Edmonton?"}],
                   "reasoning_effort": "none", "max_tokens": 200, "tools": TOOLS})
    tc = m.get("tool_calls") or []
    name = tc[0]["function"]["name"] if tc else ""
    args_ok = False
    if tc:
        try:
            parsed = json.loads(tc[0]["function"].get("arguments") or "{}")
            args_ok = "edmonton" in str(parsed.get("city", "")).lower()
        except Exception:
            args_ok = False
    ok = r.status_code == 200 and bool(tc) and name == "get_weather" and args_ok
    record("PASS" if ok else "FAIL", r.status_code, "OAI tools + args", f"tool_calls={len(tc)} name={name!r} args_ok={args_ok}")
    if not ok:
        record("SKIP", 0, "OAI tool continuation", "skipped: initial tool call failed")
        return
    r2, d2, m2 = oai({"model": MODEL, "reasoning_effort": "none", "max_tokens": 120, "tools": TOOLS,
                      "messages": [
                          {"role": "user", "content": "Weather in Edmonton?"},
                          {"role": "assistant", "content": m.get("content"), "tool_calls": tc},
                          {"role": "tool", "tool_call_id": tc[0]["id"], "content": '{"temp_c": -12, "condition": "snow"}'},
                      ]})
    txt = (m2.get("content") or "").lower()
    ok2 = r2.status_code == 200 and ("-12" in txt or "snow" in txt or "12" in txt)
    record("PASS" if ok2 else "FAIL", r2.status_code, "OAI tool continuation", safe(m2))


def vision_single():
    r, d, m = oai({"model": MODEL, "reasoning_effort": "none", "max_tokens": 60,
                   "messages": [{"role": "user", "content": [
                       {"type": "image_url", "image_url": {"url": RED_PNG}},
                       {"type": "text", "text": "What color is this image? Answer briefly."},
                   ]}]})
    ok = r.status_code == 200 and bool((m.get("content") or "").strip())
    record("PASS" if ok else "FAIL", r.status_code, "OAI vision single image", safe(m, 50))


def vision_multi():
    r, d, m = oai({"model": MODEL, "reasoning_effort": "none", "max_tokens": 60,
                   "messages": [{"role": "user", "content": [
                       {"type": "image_url", "image_url": {"url": RED_PNG}},
                       {"type": "image_url", "image_url": {"url": RED_PNG}},
                       {"type": "text", "text": "How many images are attached?"},
                   ]}]})
    ok = r.status_code == 200 and bool((m.get("content") or "").strip())
    record("PASS" if ok else "FAIL", r.status_code, "OAI vision multi-image", safe(m, 50))


def max_tokens():
    r, d, m = oai({"model": MODEL, "messages": [{"role": "user", "content": "Say hi"}],
                   "reasoning_effort": "none", "max_tokens": 8192})
    record("PASS" if r.status_code == 200 else "FAIL", r.status_code, "OAI max_tokens=8k", safe(m, 30))


def truncation():
    r, d, m = oai({"model": MODEL, "messages": [{"role": "user", "content": "Tell me a very long story."}],
                   "reasoning_effort": "none", "max_tokens": 5})
    fin = d.get("choices", [{}])[0].get("finish_reason")
    ct = (d.get("usage") or {}).get("completion_tokens", 0)
    ok = r.status_code == 200 and fin == "length" and ct <= 8
    record("PASS" if ok else "FAIL", r.status_code, "OAI truncation max_tokens=5",
           f"finish={fin} completion_tokens={ct}")


def usage():
    r, d, m = oai({"model": MODEL, "messages": [{"role": "user", "content": "hi"}],
                   "reasoning_effort": "none", "max_tokens": 10})
    u = d.get("usage", {})
    ok = bool(u.get("prompt_tokens")) and MODEL in (d.get("model") or "")
    record("PASS" if ok else "FAIL", r.status_code, "OAI usage + model echo",
           f"prompt={u.get('prompt_tokens')} completion={u.get('completion_tokens')} model={d.get('model')!r}")


def resources():
    r, d, m = oai({"model": MODEL, "messages": [{"role": "user", "content": "hi"}],
                   "reasoning_effort": "none", "max_tokens": 10})
    res = d.get("resources", {})
    record("PASS" if r.status_code == 200 and "model" in res else "FAIL", r.status_code,
           "OAI resources block", f"keys={sorted(res.keys())}")


# ── Thinking (toggle mode: enable_thinking) ──────────────────────────────────

def think_on_medium():
    r, d, m = oai({"model": MODEL, "messages": [{"role": "user", "content": HARD}],
                   "reasoning_effort": "medium", "max_tokens": 4096, "temperature": 1.0, "top_p": 0.95})
    rc = _rc(m); content = m.get("content") or ""
    ok = r.status_code == 200 and bool(rc) and "59" in content
    record("PASS" if ok else "FAIL", r.status_code,
           "OAI think ON medium + answer", f"rc_len={len(rc)} ans_59={'59' in content} {safe(m, 40)!r}")


def think_on_high():
    r, d, m = oai({"model": MODEL, "messages": [{"role": "user", "content": HARD}],
                   "reasoning_effort": "high", "max_tokens": 4096, "temperature": 1.0, "top_p": 0.95})
    rc = _rc(m); content = m.get("content") or ""
    ok = r.status_code == 200 and bool(rc) and "59" in content
    record("PASS" if ok else "FAIL", r.status_code,
           "OAI think ON high + answer", f"rc_len={len(rc)} ans_59={'59' in content}")


def think_off():
    r, d, m = oai({"model": MODEL, "messages": [{"role": "user", "content": "Capital of France?"}],
                   "reasoning_effort": "none", "max_tokens": 8000, "temperature": 0})
    rc = _rc(m); ct = (d.get("usage") or {}).get("completion_tokens", 0)
    ok = r.status_code == 200 and not rc and ct <= OFF_MAX_TOKENS and "paris" in (m.get("content") or "").lower()
    record("PASS" if ok else "FAIL", r.status_code,
           "OAI think OFF + cap", f"rc_len={len(rc)} ct={ct}/{OFF_MAX_TOKENS} {safe(m, 30)!r}")


def think_budget():
    r, d, m = oai({"model": MODEL, "messages": [{"role": "user", "content": HARD}],
                   "thinking_token_budget": 2000, "max_tokens": 8192, "temperature": 1.0})
    rc = _rc(m); ct = (d.get("usage") or {}).get("completion_tokens", 0)
    record("PASS" if r.status_code == 200 and bool(rc) and ct <= 2600 else "FAIL", r.status_code,
           "OAI fake token-budget", f"rc_len={len(rc)} completion_tokens={ct} (budget 2000)")


def think_stream():
    rn = cn = 0; ctext = []
    with req("POST", "/v1/chat/completions", {"model": MODEL, "messages": [{"role": "user", "content": HARD}],
             "reasoning_effort": "medium", "max_tokens": 4096, "temperature": 1.0, "top_p": 0.95,
             "stream": True, "stream_options": {"include_usage": True}}, stream=True) as r:
        for line in r.iter_lines():
            if not line.startswith("data:") or "[DONE]" in line:
                continue
            try:
                o = json.loads(line[5:].strip())
            except Exception:
                continue
            for ch in o.get("choices", []):
                dd = ch.get("delta", {})
                if dd.get("reasoning") or dd.get("reasoning_content"):
                    rn += 1
                if dd.get("content"):
                    cn += 1
                    ctext.append(dd["content"])
    full_c = "".join(ctext)
    ok = r.status_code == 200 and rn > 0 and cn > 0 and "59" in full_c
    record("PASS" if ok else "FAIL", r.status_code,
           "OAI stream think ON + answer", f"reasoning_deltas={rn} content_deltas={cn} ans_59={'59' in full_c}")


# ── OpenWebUI meta-tasks ─────────────────────────────────────────────────────

def _meta(signal, name, cap):
    r, d, m = oai({"model": MODEL, "messages": [{"role": "user",
                   "content": f"{signal} for: The quick brown fox jumps over the lazy dog."}],
                   "max_tokens": cap, "temperature": 0})
    rc = _rc(m); ct = (d.get("usage") or {}).get("completion_tokens", 0)
    record("PASS" if r.status_code == 200 and not rc and bool(m.get("content")) and ct <= cap else "FAIL", r.status_code,
           f"OAI meta {name}", f"rc_len={len(rc)} completion_tokens={ct} (cap {cap}) {safe(m, 30)!r}")


def meta_title():     _meta("Generate a concise, 3-5 word title", "title", 80)
def meta_tags():      _meta("Generate 1-3 broad tags", "tags", 60)
def meta_followups(): _meta("Suggest 3-5 relevant follow-up questions", "followups", 220)


# ── Anthropic /v1/messages parity ────────────────────────────────────────────

def ant_basic():
    r = req("POST", "/v1/messages", {"model": MODEL, "max_tokens": 30, "temperature": 0,
            "thinking": {"type": "disabled"},
            "messages": [{"role": "user", "content": "What is 3+3? Just the number."}]})
    d = r.json(); t = next((b.get("text", "") for b in d.get("content", []) if b.get("type") == "text"), "")
    ok = r.status_code == 200 and "6" in t
    record("PASS" if ok else "FAIL", r.status_code, "ANT basic + answer", f"{t[:50]!r}")


def ant_stream():
    etypes = set(); text_parts = []
    with req("POST", "/v1/messages", {"model": MODEL, "max_tokens": 30, "stream": True,
             "thinking": {"type": "disabled"}, "messages": [{"role": "user", "content": "Say hi"}]},
             stream=True) as r:
        for l in r.iter_lines():
            if l.startswith("event:"):
                etypes.add(l.split(":", 1)[1].strip())
            elif l.startswith("data:"):
                try:
                    ev = json.loads(l[5:].strip())
                    if ev.get("type") == "content_block_delta" and ev.get("delta", {}).get("type") == "text_delta":
                        text_parts.append(ev["delta"].get("text", ""))
                except Exception:
                    pass
    ok = r.status_code == 200 and "message_stop" in etypes and bool("".join(text_parts).strip())
    record("PASS" if ok else "FAIL", r.status_code, "ANT streaming", f"types={sorted(etypes)} text={''.join(text_parts)[:30]!r}")


def ant_system():
    r = req("POST", "/v1/messages", {"model": MODEL, "max_tokens": 30, "thinking": {"type": "disabled"},
            "system": "You are a pirate.", "messages": [{"role": "user", "content": "Hello!"}]})
    d = r.json(); t = next((b.get("text", "") for b in d.get("content", []) if b.get("type") == "text"), "")
    record("PASS" if r.status_code == 200 and bool(t) else "FAIL", r.status_code, "ANT system", f"{t[:50]!r}")


def ant_stop():
    r = req("POST", "/v1/messages", {"model": MODEL, "max_tokens": 100, "thinking": {"type": "disabled"},
            "stop_sequences": ["5"], "messages": [{"role": "user", "content": "Continue: 1, 2, 3, 4,"}]})
    d = r.json(); t = next((b.get("text", "") for b in d.get("content", []) if b.get("type") == "text"), "")
    ok = r.status_code == 200 and d.get("stop_reason") in ("stop_sequence", "end_turn") and "5" not in t
    record("PASS" if ok else "FAIL", r.status_code, "ANT stop_sequences", f"stop_reason={d.get('stop_reason')} {t[:40]!r}")


def ant_maxtok():
    r = req("POST", "/v1/messages", {"model": MODEL, "max_tokens": 5, "thinking": {"type": "disabled"},
            "messages": [{"role": "user", "content": "Tell me a very long story."}]})
    d = r.json()
    ok = r.status_code == 200 and d.get("stop_reason") == "max_tokens"
    record("PASS" if ok else "FAIL", r.status_code, "ANT max_tokens truncation",
           f"stop_reason={d.get('stop_reason')} out={d.get('usage', {}).get('output_tokens')}")


def ant_tools():
    r = req("POST", "/v1/messages", {"model": MODEL, "max_tokens": 200, "thinking": {"type": "disabled"},
            "messages": [{"role": "user", "content": "Weather in Edmonton?"}], "tools": ANT_TOOLS})
    d = r.json(); blocks = d.get("content", [])
    tub = [b for b in blocks if b.get("type") == "tool_use"]
    ok = r.status_code == 200 and bool(tub) and tub[0].get("name") == "get_weather"
    record("PASS" if ok else "FAIL", r.status_code, "ANT tools", f"tool_use_blocks={len(tub)}")
    if not ok:
        record("SKIP", 0, "ANT tool continuation", "skipped: initial tool_use failed")
        return
    r2 = req("POST", "/v1/messages", {"model": MODEL, "max_tokens": 120, "thinking": {"type": "disabled"},
             "tools": ANT_TOOLS, "messages": [
                 {"role": "user", "content": "Weather in Edmonton?"},
                 {"role": "assistant", "content": blocks},
                 {"role": "user", "content": [{"type": "tool_result", "tool_use_id": tub[0]["id"],
                                               "content": '{"temp_c": -12, "condition": "snow"}'}]},
             ]})
    d2 = r2.json(); t2 = next((b.get("text", "") for b in d2.get("content", []) if b.get("type") == "text"), "")
    ok2 = r2.status_code == 200 and ("-12" in t2.lower() or "snow" in t2.lower() or "12" in t2.lower())
    record("PASS" if ok2 else "FAIL", r2.status_code, "ANT tool continuation", f"{t2[:50]!r}")


def ant_think_on():
    r = req("POST", "/v1/messages", {"model": MODEL, "max_tokens": 4096,
            "messages": [{"role": "user", "content": HARD}],
            "thinking": {"type": "enabled", "budget_tokens": 4096}})
    d = r.json(); blocks = d.get("content", [])
    has = any(b.get("type") == "thinking" for b in blocks)
    txt = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
    ok = r.status_code == 200 and has and "59" in txt
    record("PASS" if ok else "FAIL", r.status_code, "ANT think ON + answer",
           f"has_thinking={has} ans_59={'59' in txt} types={[b.get('type') for b in blocks]}")


def ant_think_off():
    r = req("POST", "/v1/messages", {"model": MODEL, "max_tokens": 8000, "temperature": 0,
            "thinking": {"type": "disabled"}, "messages": [{"role": "user", "content": "Capital of France?"}]})
    d = r.json(); blocks = d.get("content", [])
    has = any(b.get("type") == "thinking" for b in blocks)
    ot = d.get("usage", {}).get("output_tokens", 0)
    ok = r.status_code == 200 and not has and ot <= OFF_MAX_TOKENS
    record("PASS" if ok else "FAIL", r.status_code, "ANT think OFF",
           f"has_thinking={has} output_tokens={ot}")


def ant_count_tokens():
    r = req("POST", "/v1/messages/count_tokens", {"model": MODEL,
            "messages": [{"role": "user", "content": "Hello world, count these tokens."}]})
    d = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    ok = r.status_code == 200 and isinstance(d.get("input_tokens"), int) and d["input_tokens"] > 0
    record("PASS" if ok else "FAIL", r.status_code, "ANT count_tokens", f"input_tokens={d.get('input_tokens')}")


# ── Guardrails, lightweight prompt_logprobs smoke & catalog ──────────────────

def completions_prompt_logprobs_smoke():
    """Lightweight single-request smoke for /v1/completions echo+logprobs (~15-tok prompt)."""
    t0 = time.time()
    r = req("POST", "/v1/completions", {
        "model": MODEL, "prompt": "The capital of France is Paris. The capital of Canada is",
        "max_tokens": 1, "temperature": 0, "echo": True, "logprobs": 1,
    }, timeout=120)
    dt = time.time() - t0
    ok = r.status_code == 200 and bool(r.json().get("choices"))
    record("PASS" if ok else "FAIL", r.status_code, "OAI /v1/completions prompt_logprobs (smoke)",
           f"{r.status_code} in {dt:.1f}s" if ok else f"body={r.text[:80]}")


def guard_embed():
    r = req("GET", "/v1/models?all=true")
    embed = next((m["id"] for m in r.json().get("data", []) if m.get("type") == "embedding"), None)
    if not embed:
        record("SKIP", 0, "Guard: embed via ANT", "no embed model")
        return
    r2 = req("POST", "/v1/messages", {"model": embed, "max_tokens": 10,
             "messages": [{"role": "user", "content": "test"}]})
    record("EXP" if r2.status_code == 400 else "FAIL", r2.status_code, "Guard: embed via ANT",
           f"code={r2.json().get('error', {}).get('code', '')}")


def guard_badmodel():
    r = req("POST", "/v1/chat/completions", {"model": "fake-xyz",
            "messages": [{"role": "user", "content": "test"}]})
    record("EXP" if r.status_code == 404 else "FAIL", r.status_code, "Guard: bad model",
           str(r.json().get("error", ""))[:50])


def catalog():
    r = req("GET", "/v1/models")
    m = next((x for x in r.json().get("data", []) if x["id"] == MODEL), None)
    if not m:
        record("FAIL", 0, "Catalog entry", "not found")
        return
    c = m.get("capabilities", {})
    ok = c.get("reasoning") and c.get("tools") and c.get("vision") and m.get("context_window") == 131072
    record("PASS" if ok else "FAIL", r.status_code, "Catalog capabilities",
           f"vision={c.get('vision')} tools={c.get('tools')} reasoning={c.get('reasoning')} "
           f"ctx={m.get('context_window')} max_out={m.get('max_completion_tokens')}")


print("=" * 68, flush=True)
print(f"{MODEL} comprehensive gateway test (TP1, always-on, vision)", flush=True)
print("=" * 68, flush=True)
TESTS = [
    ready_basic, stream, temp0, temp_topk, stop_seq, system, tools_oai,
    vision_single, vision_multi, max_tokens, truncation, usage, resources,
    think_on_medium, think_on_high, think_off, think_budget, think_stream,
    meta_title, meta_tags, meta_followups,
    ant_basic, ant_stream, ant_system, ant_stop, ant_maxtok, ant_tools,
    ant_think_on, ant_think_off, ant_count_tokens,
    completions_prompt_logprobs_smoke,
    guard_embed, guard_badmodel, catalog,
]
for t in TESTS:
    try:
        t()
    except Exception as e:
        record("ERR", 0, t.__name__, str(e)[:140])

p = sum(1 for x in results if x[0] == "PASS")
e = sum(1 for x in results if x[0] == "EXP")
f = sum(1 for x in results if x[0] in ("FAIL", "ERR"))
s = sum(1 for x in results if x[0] == "SKIP")
print(f"\n{'=' * 68}\nResults: {p} passed, {e} expected, {f} failed/err, {s} skipped of {len(results)}",
      flush=True)
if f > 0:
    sys.exit(1)
