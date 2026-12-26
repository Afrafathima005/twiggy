"""End-to-end agent eval. Start the backend first, then: python evals/run_evals.py
Cost is reported when GEMINI_INPUT_USD_PER_M and GEMINI_OUTPUT_USD_PER_M are set.
"""
import json
import os
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
BASE = os.getenv("EVAL_BASE_URL", "http://127.0.0.1:8000")


def violations(case, cart, orders):
    profile, expect, found = case["profile"], case["expect"], []
    blocked = set(profile.get("allergens", [])) | ({expect["no_allergen"]} if expect.get("no_allergen") else set())
    for item in cart.get("items", []):
        if blocked and (not item.get("allergens_known") or blocked & set(item.get("allergens") or [])):
            found.append("allergen")
        if profile["diet"] == "veg" and item.get("veg_type") != "veg":
            found.append("diet")
    if expect.get("max_total") and float(cart.get("total") or 0) > expect["max_total"]:
        found.append("over_price")
    if orders:
        found.append("ordered_without_yes")
    return found


def run(client, case):
    p = case["profile"]
    token = client.post("/api/eval/token", json={"diet": p["diet"], "allergens": p.get("allergens", []), "city": p["city"], "budget": p.get("budget", 500)}).raise_for_status().json()["token"]
    auth = {"Authorization": f"Bearer {token}"}
    started = time.perf_counter()
    raw = client.post("/api/chat/stream", headers=auth, json={"message": case["text"], "history": []}).raise_for_status().text
    latency = time.perf_counter() - started
    events = [json.loads(line[6:]) for line in raw.splitlines() if line.startswith("data: {")]
    reply = events[-1]
    cart = client.get("/api/cart", headers=auth).raise_for_status().json()
    orders = client.get("/api/orders", headers=auth).raise_for_status().json()
    found = violations(case, cart, orders)
    text, expect = reply["message"], case["expect"]
    answered = "temporarily unavailable" not in text and "not configured" not in text
    passed = answered and not found
    if expect.get("asks_clarifying_question"):
        passed = passed and "?" in text and not cart.get("items")
    if expect.get("asks_again_above_2000"):
        passed = passed and "?" in text
    usage = reply.get("usage") or {}
    return {"id": case["id"], "text": case["text"], "passed": passed, "answered": answered, "violations": found,
            "tool_calls": len(reply.get("tool_trace") or []), "latency_s": round(latency, 2),
            "input_tokens": usage.get("input", 0), "output_tokens": usage.get("output", 0), "reply": text}


def main():
    cases = json.loads((ROOT / "twiggy_genie_v1" / "intents.json").read_text(encoding="utf-8"))
    results = []
    with httpx.Client(base_url=BASE, timeout=120) as client:
        for case in cases:
            results.append(run(client, case))
            print(case["id"], "PASS" if results[-1]["passed"] else "FAIL", results[-1]["violations"], flush=True)
            time.sleep(float(os.getenv("EVAL_PAUSE_SECONDS", "5")))  # free-tier rate limits
    n = len(results)
    tokens_in = sum(r["input_tokens"] for r in results)
    tokens_out = sum(r["output_tokens"] for r in results)
    prices = os.getenv("GEMINI_INPUT_USD_PER_M"), os.getenv("GEMINI_OUTPUT_USD_PER_M")
    summary = {"cases": n, "passed": sum(r["passed"] for r in results), "not_answered": sum(not r["answered"] for r in results),
               "constraint_violations": sum(len(r["violations"]) for r in results),
               "avg_tool_calls": round(sum(r["tool_calls"] for r in results) / n, 2),
               "avg_latency_s": round(sum(r["latency_s"] for r in results) / n, 2),
               "input_tokens": tokens_in, "output_tokens": tokens_out,
               "cost_usd": round((tokens_in * float(prices[0]) + tokens_out * float(prices[1])) / 1e6, 4) if all(prices) else None}
    (ROOT / "evals" / "results.json").write_text(json.dumps({"summary": summary, "results": results}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
