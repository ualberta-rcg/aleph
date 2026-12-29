"""Qwen4-35B-A3B-abliterated comprehensive gateway test.

SC117/Qwen4-35B-A3B-abliterated-UD-GGUF (UD-Q4_K_M + mmproj-BF16.gguf, 1x L40S,
llama.cpp server-cuda). Mixed-case public card id `Qwen4-35B-A3B-abliterated`
routed to K8s ISVC `qwen4-35b-a3b-abliterated`. Effort-level thinking
(low/high/xhigh; medium aliases to high; off via enable_thinking=false), image
vision, tool calling, OpenAI + Anthropic surfaces, load/stress, and recovery.

Run externally via the public edge + Tyk auth (preferred):
  GW_URL=https://inference.vulcan.alliancecan.ca TYK_KEY=<key> \
      MODEL=Qwen4-35B-A3B-abliterated python3 models/qwen4-35b-a3b-abliterated/test.py
"""
import concurrent.futures as cf
import httpx, os, time

G = os.environ.get("GW_URL", "http://localhost:8080")
_KEY = os.environ.get("TYK_KEY")
_HEADERS = {"Authorization": f"Bearer {_KEY}"} if _KEY else {}
_VERIFY = os.environ.get("GW_INSECURE", "").lower() not in ("1", "true", "yes", "on")
MODEL = os.environ.get("MODEL", "Qwen4-35B-A3B-abliterated")
HARD = ("A farmer has 17 sheep. All but 9 die. How many sheep are left? "
        "Take that number, multiply by 7, then subtract 4. Show your reasoning.")
RED_PNG = ("data:image/png;base64,"
           "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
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
    d = r.json()
    return r, d, d["choices"][0]["message"]


def safe(m, n=60):
    c = m.get("content") or ""
    return (c[:n] + "…") if len(c) > n else c


TOOLS = [{"type": "function", "function": {
    "name": "get_weather", "description": "Get weather for a city",
    "parameters": {"type": "object", "properties": {"city": {"type": "string"}},
                   "required": ["city"]}}}]
ANT_TOOLS = [{"name": "get_weather", "description": "Get weather",
              "input_schema": {"type": "object",
                               "properties": {"city": {"type": "string"}},
                               "required": ["city"]}}]


def wake():
    body = {"model": MODEL, "messages": [{"role": "user", "content": "Say hi"}],
            "reasoning_effort": "none", "max_tokens": 30, "temperature": 0}
    for attempt in range(60):
        r = req("POST", "/v1/chat/completions", body)
        if r.status_code == 200:
            m = r.json()["choices"][0]["message"]
            record("PASS", 200, "WAKE + OAI basic", f"attempts={attempt+1} content={safe(m,30)!r}")
            return
        if r.status_code == 503:
            time.sleep(5); continue
        record("FAIL", r.status_code, "WAKE + OAI basic", f"unexpected status body={r.text[:100]}")
        return
    record("FAIL", 503, "WAKE + OAI basic", "timed out waiting for warm model")


def stream():
    with req("POST", "/v1/chat/completions", {"model": MODEL,
             "messages": [{"role": "user", "content": "Count 1 to 3"}], "max_tokens": 40,
             "reasoning_effort": "none", "stream": True}, stream=True) as r:
        n = len([l for l in r.iter_lines() if l.startswith("data:") and "[DONE]" not in l])
    record("PASS" if r.status_code == 200 and n > 0 else "FAIL", r.status_code, "OAI streaming", f"{n} chunks")


def temp0():
    r, d, m = oai({"model": MODEL, "messages": [{"role": "user", "content": "Capital of France? One word."}],
                   "reasoning_effort": "none", "max_tokens": 30, "temperature": 0})
    ok = r.status_code == 200 and "paris" in (m.get("content") or "").lower()
    record("PASS" if ok else "FAIL", r.status_code, "OAI temp=0 + answer", safe(m))


def temp_topk():
    r, d, m = oai({"model": MODEL, "messages": [{"role": "user", "content": "Say hello"}],
                   "reasoning_effort": "none", "max_tokens": 30, "temperature": 0.7, "top_k": 20, "top_p": 0.8})
    record("PASS" if r.status_code == 200 and m.get("content") else "FAIL", r.status_code, "OAI sampling params", safe(m))


def stop_seq():
    r, d, m = oai({"model": MODEL, "messages": [{"role": "user", "content": "Count from 1 to 9 separated by commas: 1, 2, 3, 4,"}],
                   "reasoning_effort": "none", "max_tokens": 100, "temperature": 0, "stop": ["5"]})
    fin = d["choices"][0].get("finish_reason")
    record("PASS" if r.status_code == 200 and fin == "stop" else "FAIL", r.status_code,
           "OAI stop sequences", f"finish={fin} {safe(m)}")


def system():
    r, d, m = oai({"model": MODEL, "messages": [
                   {"role": "system", "content": "You are a pirate. Speak like a pirate."},
                   {"role": "user", "content": "Hello!"}],
                   "reasoning_effort": "none", "max_tokens": 40})
    record("PASS" if r.status_code == 200 and m.get("content") else "FAIL", r.status_code, "OAI system prompt", safe(m))


def tools_oai():
    r, d, m = oai({"model": MODEL, "messages": [{"role": "user", "content": "What is the weather in Edmonton?"}],
                   "reasoning_effort": "none", "max_tokens": 200, "temperature": 0, "tools": TOOLS})
    tc = m.get("tool_calls") or []
    name = tc[0]["function"]["name"] if tc else ""
    ok = r.status_code == 200 and tc and name == "get_weather"
    record("PASS" if ok else "FAIL", r.status_code, "OAI tools", f"tool_calls={len(tc)} name={name!r}")


def tools_think():
    r, d, m = oai({"model": MODEL, "messages": [{"role": "user", "content": "What is the weather in Edmonton?"}],
                   "reasoning_effort": "low", "max_tokens": 1024, "tools": TOOLS})
    tc = m.get("tool_calls") or []
    rc = _rc(m)
    ok = r.status_code == 200 and bool(tc) and tc[0]["function"]["name"] == "get_weather"
    record("PASS" if ok else "FAIL", r.status_code, "OAI tools + think ON",
           f"tool_calls={len(tc)} rc_len={len(rc)}")


def vision():
    r, d, m = oai({"model": MODEL, "reasoning_effort": "none", "max_tokens": 60, "temperature": 0,
                   "messages": [{"role": "user", "content": [
                       {"type": "text", "text": "What single color is this image? One word."},
                       {"type": "image_url", "image_url": {"url": RED_PNG}}]}]})
    ok = r.status_code == 200 and bool((m.get("content") or "").strip())
    record("PASS" if ok else "FAIL", r.status_code, "OAI vision (mmproj-BF16)", safe(m))


def truncation():
    r, d, m = oai({"model": MODEL, "messages": [{"role": "user", "content": "Tell me a very long story."}],
                   "reasoning_effort": "none", "max_tokens": 5})
    fin = d["choices"][0].get("finish_reason")
    ct = (d.get("usage") or {}).get("completion_tokens", 0)
    ok = r.status_code == 200 and fin == "length" and ct <= 8
    record("PASS" if ok else "FAIL", r.status_code, "OAI truncation max_tokens=5", f"finish={fin} ct={ct}")


def usage_and_echo():
    r, d, m = oai({"model": MODEL, "messages": [{"role": "user", "content": "hi"}],
                   "reasoning_effort": "none", "max_tokens": 16})
    u = d.get("usage") or {}
    ok = r.status_code == 200 and u.get("prompt_tokens") and MODEL in (d.get("model") or "")
    record("PASS" if ok else "FAIL", r.status_code, "OAI usage + exact mixed-case echo",
           f"prompt={u.get('prompt_tokens')} comp={u.get('completion_tokens')} model={d.get('model')!r}")


def resources_block():
    r, d, m = oai({"model": MODEL, "messages": [{"role": "user", "content": "hi"}],
                   "reasoning_effort": "none", "max_tokens": 16})
    res = d.get("resources") or {}
    record("PASS" if r.status_code == 200 and "model" in res else "FAIL", r.status_code,
           "OAI resources block", f"keys={sorted(res.keys())}")


def think_on_high():
    r, d, m = oai({"model": MODEL, "messages": [{"role": "user", "content": HARD}],
                   "reasoning_effort": "high", "max_tokens": 4096, "temperature": 0})
    rc = _rc(m); content = m.get("content") or ""
    ok = r.status_code == 200 and bool(rc) and "59" in content
    record("PASS" if ok else "FAIL", r.status_code, "OAI think ON high + answer 59",
           f"rc_len={len(rc)} content={safe(m,40)!r}")


def think_on_medium_alias():
    r, d, m = oai({"model": MODEL, "messages": [{"role": "user", "content": HARD}],
                   "reasoning_effort": "medium", "max_tokens": 4096, "temperature": 0})
    rc = _rc(m)
    record("PASS" if r.status_code == 200 and bool(rc) else "FAIL", r.status_code,
           "OAI think ON medium (aliased->high)", f"rc_len={len(rc)}")


def think_effort_scales():
    lens = {}
    for eff in ("low", "high", "xhigh"):
        r, d, m = oai({"model": MODEL, "messages": [{"role": "user", "content": "What is 17*13? Show reasoning."}],
                       "reasoning_effort": eff, "max_tokens": 1024, "temperature": 0})
        if r.status_code != 200:
            record("FAIL", r.status_code, "OAI effort levels distinct (low/high/xhigh)", f"{eff} -> {r.status_code}")
            return
        lens[eff] = len(_rc(m))
    ok = len(set(lens.values())) == 3 and lens["low"] < lens["high"] and lens["low"] < lens["xhigh"]
    record("PASS" if ok else "FAIL", 200, "OAI effort levels distinct (low/high/xhigh)",
           f"rc_len low={lens['low']} high={lens['high']} xhigh={lens['xhigh']}")


def think_off():
    r, d, m = oai({"model": MODEL, "messages": [{"role": "user", "content": "Capital of France? One word."}],
                   "reasoning_effort": "none", "max_tokens": 4096, "temperature": 0})
    rc = _rc(m); ct = (d.get("usage") or {}).get("completion_tokens", 0)
    ok = r.status_code == 200 and not rc and ct <= 64 and "paris" in (m.get("content") or "").lower()
    record("PASS" if ok else "FAIL", r.status_code, "OAI think OFF",
           f"rc_len={len(rc)} ct={ct} {safe(m,30)!r}")


def think_stream():
    rn = cn = 0
    with req("POST", "/v1/chat/completions", {"model": MODEL, "messages": [{"role": "user", "content": HARD}],
             "reasoning_effort": "low", "max_tokens": 2048, "temperature": 0, "stream": True,
             "stream_options": {"include_usage": True}}, stream=True) as r:
        for line in r.iter_lines():
            if not line.startswith("data:") or "[DONE]" in line:
                continue
            try:
                import json
                o = json.loads(line[5:].strip())
            except Exception:
                continue
            for ch in o.get("choices", []):
                dd = ch.get("delta") or {}
                if dd.get("reasoning") or dd.get("reasoning_content"): rn += 1
                if dd.get("content"): cn += 1
    record("PASS" if r.status_code == 200 and rn > 0 and cn > 0 else "FAIL", r.status_code,
           "OAI stream think ON", f"reasoning_deltas={rn} content_deltas={cn}")


def _meta(signal, name, cap):
    r, d, m = oai({"model": MODEL, "messages": [{"role": "user",
                   "content": f"{signal} for: The quick brown fox jumps over the lazy dog."}],
                   "max_tokens": 512, "temperature": 0})
    rc = _rc(m); ct = (d.get("usage") or {}).get("completion_tokens", 0)
    ok = r.status_code == 200 and not rc and ct <= cap
    record("PASS" if ok else "FAIL", r.status_code, f"OAI meta {name}",
           f"rc_len={len(rc)} ct={ct} (cap {cap}) {safe(m,30)!r}")


def meta_title():     _meta("Generate a concise, 3-5 word title", "title", 100)
def meta_tags():      _meta("Generate 1-3 broad tags", "tags", 100)
def meta_followups(): _meta("Suggest 3-5 relevant follow-up questions", "followups", 250)


def ant_basic():
    r = req("POST", "/v1/messages", {"model": MODEL, "max_tokens": 30, "temperature": 0,
            "thinking": {"type": "disabled"},
            "messages": [{"role": "user", "content": "What is 3+3? Just the number."}]})
    d = r.json()
    t = next((b.get("text", "") for b in d.get("content", []) if b.get("type") == "text"), "")
    record("PASS" if r.status_code == 200 and "6" in t else "FAIL", r.status_code, "ANT basic", f"{t[:40]!r}")


def ant_stream():
    with req("POST", "/v1/messages", {"model": MODEL, "max_tokens": 30, "stream": True,
             "thinking": {"type": "disabled"},
             "messages": [{"role": "user", "content": "Say hi"}]}, stream=True) as r:
        etypes = set(l.split(": ", 1)[1].strip() for l in r.iter_lines() if l.startswith("event:"))
    record("PASS" if r.status_code == 200 and "content_block_delta" in etypes else "FAIL",
           r.status_code, "ANT streaming", f"types={sorted(etypes)}")


def ant_tools():
    r = req("POST", "/v1/messages", {"model": MODEL, "max_tokens": 200, "temperature": 0,
            "thinking": {"type": "disabled"},
            "messages": [{"role": "user", "content": "What is the weather in Edmonton?"}], "tools": ANT_TOOLS})
    d = r.json()
    tub = [b for b in d.get("content", []) if b.get("type") == "tool_use"]
    record("PASS" if r.status_code == 200 and tub else "FAIL", r.status_code, "ANT tools", f"tool_use={len(tub)}")


def ant_think_on():
    r = req("POST", "/v1/messages", {"model": MODEL, "max_tokens": 4096,
            "thinking": {"type": "enabled", "budget_tokens": 2000},
            "messages": [{"role": "user", "content": HARD}]})
    d = r.json(); blocks = d.get("content", [])
    has = any(b.get("type") == "thinking" for b in blocks)
    record("PASS" if r.status_code == 200 and has else "FAIL", r.status_code, "ANT think ON",
           f"has_thinking={has} types={[b.get('type') for b in blocks]}")


def ant_think_off():
    r = req("POST", "/v1/messages", {"model": MODEL, "max_tokens": 4096, "temperature": 0,
            "thinking": {"type": "disabled"},
            "messages": [{"role": "user", "content": "Capital of France? One word."}]})
    d = r.json(); blocks = d.get("content", [])
    has = any(b.get("type") == "thinking" for b in blocks)
    txt = next((b.get("text", "") for b in blocks if b.get("type") == "text"), "")
    ok = r.status_code == 200 and not has and "paris" in txt.lower()
    record("PASS" if ok else "FAIL", r.status_code, "ANT think OFF", f"has_thinking={has} text={txt[:40]!r}")


def guard_badmodel():
    r = req("POST", "/v1/chat/completions", {"model": "fake-xyz", "messages": [{"role": "user", "content": "test"}]})
    record("EXP" if r.status_code == 404 else "FAIL", r.status_code, "Guard: bad model",
           str(r.json().get("error", ""))[:50])


def catalog():
    r = req("GET", "/v1/models")
    m = next((x for x in r.json().get("data", []) if x["id"] == MODEL), None)
    if not m:
        record("FAIL", r.status_code, "Catalog exact mixed-case ID", f"{MODEL!r} not found"); return
    c = m.get("capabilities") or {}
    ok = c.get("vision") and c.get("tools") and c.get("reasoning") and m.get("context_window") == 524288
    record("PASS" if ok else "FAIL", r.status_code, "Catalog capabilities",
           f"id={m['id']!r} vision={c.get('vision')} tools={c.get('tools')} reasoning={c.get('reasoning')} ctx={m.get('context_window')}")


def _filler(words):
    vocab = ["alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta", "theta", "iota", "kappa"]
    return " ".join(vocab[i % len(vocab)] for i in range(words))


def workload_and_recovery():
    # 1. Long prefill + prefix-cache repeat
    prompt = _filler(8000) + "\n\nWhat is the first Greek word in the list above? One word."
    body = {"model": MODEL, "reasoning_effort": "none", "max_tokens": 30, "temperature": 0,
            "messages": [{"role": "user", "content": prompt}]}
    t0 = time.monotonic()
    r1, d1, m1 = oai(body, timeout=300)
    dt1 = time.monotonic() - t0
    t1 = time.monotonic()
    r2, d2, m2 = oai(body, timeout=300)
    dt2 = time.monotonic() - t1
    ok = (r1.status_code == 200 and r2.status_code == 200
          and "alpha" in (m1.get("content") or "").lower()
          and "alpha" in (m2.get("content") or "").lower())
    record("PASS" if ok else "FAIL", r2.status_code, "Long prefill (~8k words) + repeat",
           f"1st={dt1:.1f}s 2nd={dt2:.1f}s prompt_tok={(d1.get('usage') or {}).get('prompt_tokens')}")

    # 2. 4-way concurrent burst (2 rounds = 8 calls)
    b = {"model": MODEL, "reasoning_effort": "none", "max_tokens": 30, "temperature": 0,
         "messages": [{"role": "user", "content": "Reply with one word: ok"}]}
    def call(_):
        try:
            r = req("POST", "/v1/chat/completions", b, timeout=180)
            return r.status_code == 200 and bool(r.json()["choices"][0]["message"].get("content"))
        except Exception:
            return False
    t2 = time.monotonic()
    with cf.ThreadPoolExecutor(max_workers=4) as pool:
        oks = list(pool.map(call, range(8)))
    record("PASS" if all(oks) else "FAIL", 0, "Concurrent burst (4x2=8)",
           f"{sum(oks)}/{len(oks)} ok in {time.monotonic()-t2:.1f}s")

    # 3. Recovery check
    r, d, m = oai({"model": MODEL, "reasoning_effort": "none", "max_tokens": 20, "temperature": 0,
                   "messages": [{"role": "user", "content": "Say OK"}]})
    record("PASS" if r.status_code == 200 and m.get("content") else "FAIL", r.status_code,
           "Recovery after load", safe(m))


if __name__ == "__main__":
    print("=" * 66, flush=True)
    print(f"{MODEL} comprehensive gateway test (llama.cpp GGUF)", flush=True)
    print("=" * 66, flush=True)
    for t in [wake, stream, temp0, temp_topk, stop_seq, system, tools_oai, tools_think, vision,
              truncation, usage_and_echo, resources_block,
              think_on_high, think_on_medium_alias, think_effort_scales, think_off, think_stream,
              meta_title, meta_tags, meta_followups,
              ant_basic, ant_stream, ant_tools, ant_think_on, ant_think_off,
              guard_badmodel, catalog, workload_and_recovery]:
        try:
            t()
        except Exception as e:
            record("ERR", 0, t.__name__, str(e)[:140])

    p = sum(1 for x in results if x[0] == "PASS")
    e = sum(1 for x in results if x[0] == "EXP")
    f = sum(1 for x in results if x[0] in ("FAIL", "ERR"))
    s = sum(1 for x in results if x[0] == "SKIP")
    print(f"\n{'=' * 66}\nResults: {p} passed, {e} expected, {f} failed/err, {s} skipped of {len(results)}", flush=True)
    raise SystemExit(1 if f else 0)
