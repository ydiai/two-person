"""Optional Anthropic summary adapter. LLM text is never treated as engineering evidence."""
import json
import os
import urllib.request
import urllib.error

def manager_summary(prompt, fallback):
    key = os.getenv("ANTHROPIC_API_KEY")
    if not key:
        return fallback, "deterministic"
    model = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-5")
    payload = {
        "model": model,
        "max_tokens": 900,
        "system": "你是 IC Design 專案主管助理。只根據提供資料摘要，不得杜撰量測、模擬或 sign-off。清楚標示模擬資料。",
        "messages": [{"role": "user", "content": prompt}]
    }
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json"
        },
        method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=35) as res:
            data = json.loads(res.read().decode("utf-8"))
        text = "\n".join(x.get("text", "") for x in data.get("content", []) if x.get("type") == "text")
        return (text or fallback), f"anthropic:{model}"
    except Exception as exc:
        return fallback + f"\n\n> LLM 摘要服務失敗，已回退 deterministic 模式：`{type(exc).__name__}: {exc}`", "fallback"
