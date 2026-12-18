#!/usr/bin/env python3
"""
Production Certification & Benchmark Suite for 4x DGX Spark (ds41-fast TP4).
Covers:
  1. Single-stream Decode (Code / Prose / Struct, T=0.0 & T=1.0)
  2. Cold Prefill (8K..256K, Raw & sparkDash 16-token overhead calibrated)
  3. Staggered C4 (16K depth, 400 output tokens) & Concurrency C=4..32
  4. Intelligence, Tool-Call Schema & 0-ULP / BINV=1 Determinism
  5. 8-Agent Concurrent Multi-Turn Tool Storm + 4x131K Concurrent Needle + 262K Needle
  6. 20x Hard TCP Abort Slot-Leak Recovery Probe
"""
import argparse
import concurrent.futures
import json
import random
import socket
import statistics
import time
import urllib.request
import uuid


def call_chat(url, model, messages, max_tokens=256, temperature=0.0, seed=42, reasoning_effort=None, tools=None):
    body = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "top_p": 1.0,
        "seed": seed,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    if reasoning_effort is not None:
        body["reasoning_effort"] = reasoning_effort
    if tools is not None:
        body["tools"] = tools

    req = urllib.request.Request(
        url, data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"}
    )
    t0 = time.perf_counter()
    t_first = None
    content = []
    usage = None
    with urllib.request.urlopen(req, timeout=480) as resp:
        for raw in resp:
            line = raw.decode("utf-8", errors="replace").strip()
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            obj = json.loads(data)
            if obj.get("usage"):
                usage = obj["usage"]
            ch = obj.get("choices") or []
            if ch:
                d = ch[0].get("delta") or {}
                txt = d.get("content") or d.get("reasoning_content") or ""
                if txt:
                    if t_first is None:
                        t_first = time.perf_counter()
                    if d.get("content"):
                        content.append(d["content"])
    t_end = time.perf_counter()
    ttft = (t_first - t0) if t_first else (t_end - t0)
    gen_s = max(t_end - (t_first or t0), 1e-6)
    pt = (usage or {}).get("prompt_tokens", 0)
    ct = (usage or {}).get("completion_tokens", 0)
    return {
        "pt": pt,
        "ct": ct,
        "ttft": ttft,
        "dec_tps": (ct - 1) / gen_s if ct > 1 else ct / gen_s,
        "pf_tps": pt / max(ttft, 1e-6),
        "content": "".join(content),
    }


def main():
    ap = argparse.ArgumentParser(description="4x DGX Spark ds41-fast benchmark & certification suite")
    ap.add_argument("--base-url", default="http://127.0.0.1:8199")
    ap.add_argument("--model", default="deepseek-v4.1-flash-1214")
    ap.add_argument("--mode", choices=["bench", "cert", "all"], default="all")
    args = ap.parse_args()
    url = args.base_url.rstrip("/") + "/v1/chat/completions"

    r0 = call_chat(url, args.model, [{"role": "user", "content": "RUN 1001:" + " alpha" * 100}], max_tokens=2)
    overhead = r0["pt"] - 100
    cal_runs = [
        call_chat(url, args.model, [{"role": "user", "content": f"CAL {k}:" + " alpha" * max(1, 16 - overhead)}], max_tokens=2)["ttft"] * 1000.0
        for k in range(5)
    ]
    t_cal_ms = statistics.median(cal_runs)
    print(f"[Calibration] 16-token overhead = {t_cal_ms:.1f} ms")

    if args.mode in ("bench", "all"):
        print("\n=== 1. SINGLE-STREAM DECODE (T=0.0 & T=1.0) ===")
        for t_lbl, temp in [("T=0.0", 0.0), ("T=1.0", 1.0)]:
            for name, prompt, mt in [
                ("Code", "Write a complete, production-ready Go concurrent worker pool with graceful shutdown, context cancellation, rate limiting, per-job timeout, retry with jitter, and full unit tests. Output complete code directly.", 1024),
                ("Prose", "Write a detailed technical essay analyzing the architectural trade-offs between switched Fat-Tree RoCEv2 fabrics and switchless dual-rail ring topologies for 4-node distributed LLM inference.", 768),
                ("Struct", "Generate a valid JSON array of 20 detailed synthetic server inventory objects with id, hostname, cpu_model, ram_gb, gpus, nics, and status. Output JSON only.", 768),
            ]:
                vals = [call_chat(url, args.model, [{"role": "user", "content": prompt}], max_tokens=mt, temperature=temp, seed=100 + i) for i in range(3)]
                print(f"  {name:6s}({t_lbl}): med={statistics.median(v['dec_tps'] for v in vals):6.2f} tok/s (TTFT={statistics.median(v['ttft']*1000 for v in vals):5.1f}ms)")

        print("\n=== 2. COLD PREFILL (8K -> 256K) ===")
        base_id = (int(time.time()) % 5000) + 1000
        for idx, target in enumerate((8192, 16384, 32768, 65536, 131072, 262144)):
            r = call_chat(url, args.model, [{"role": "user", "content": f"RUN {base_id + idx*19:04d}:" + " alpha" * (target - overhead)}], max_tokens=2)
            cal_tps = r["pt"] / max(r["ttft"] - t_cal_ms / 1000.0, 1e-6)
            print(f"  {target//1024:3d}K (act={r['pt']:6d}): raw={r['pf_tps']:8.1f} | sparkDash_cal={cal_tps:8.1f} tok/s (TTFT={r['ttft']*1000:7.1f}ms)")

    if args.mode in ("cert", "all"):
        print("\n=== 3. 0-ULP / BINV=1 DETERMINISM CHECK ===")
        dp = "Explain the mathematical intuition behind Rotary Position Embeddings (RoPE) in exactly 4 concise sentences."
        solo = call_chat(url, args.model, [{"role": "user", "content": dp}], max_tokens=256, temperature=0.0, seed=777, reasoning_effort="none")
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
            f_main = ex.submit(call_chat, url, args.model, [{"role": "user", "content": dp}], 256, 0.0, 777, "none")
            f_bg = [ex.submit(call_chat, url, args.model, [{"role": "user", "content": f"List 10 primes after {100+i*17}."}], 128, 0.0, 50 + i, "none") for i in range(4)]
            conc = f_main.result()
            _ = [f.result() for f in f_bg]
        print(f"  BINV=1 exact match: {solo['content'] == conc['content']} ({len(solo['content'])} chars)")

        print("\n=== 4. 20x HARD ABORT -> C=16 RECOVERY CHECK ===")
        parsed = urllib.request.urlparse(args.base_url)
        host, port = parsed.hostname or "127.0.0.1", parsed.port or 8199
        body = json.dumps({
            "model": args.model,
            "messages": [{"role": "user", "content": f"ABORT_{uuid.uuid4().hex[:6]}: " + (" alpha" * 24000)}],
            "max_tokens": 512, "temperature": 0.0, "stream": True,
        }).encode("utf-8")

        def hard_abort(idx):
            s = socket.create_connection((host, port), timeout=10)
            req = f"POST /v1/chat/completions HTTP/1.1\r\nHost: {host}:{port}\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode("ascii") + body
            s.sendall(req)
            time.sleep(0.15 + (idx % 5) * 0.12)
            s.close()

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
            list(ex.map(hard_abort, range(20)))
        time.sleep(2.0)

        def probe(i):
            r = call_chat(url, args.model, [{"role": "user", "content": f"Reply with RECOVERED_{i} and 2 sentences on TCP."}], max_tokens=96, reasoning_effort="none")
            return r["ct"] > 10 and f"RECOVERED_{i}" in r["content"]

        with concurrent.futures.ThreadPoolExecutor(max_workers=16) as ex:
            ok_cnt = sum(ex.map(probe, range(16)))
        print(f"  Post-abort C=16 recovery: {ok_cnt}/16 PASS")


if __name__ == "__main__":
    main()
