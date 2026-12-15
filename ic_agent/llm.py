
import os
from groq import Groq

from ic_agent.usage import record_usage
from ic_agent.budget import can_call_api


MODEL = os.getenv(
    "GROQ_MODEL",
    "llama-3.3-70b-versatile"
)

INPUT_PRICE = float(
    os.getenv("INPUT_PRICE_PER_MILLION", "0")
)

OUTPUT_PRICE = float(
    os.getenv("OUTPUT_PRICE_PER_MILLION", "0")
)


def call_groq(
    prompt,
    agent="Engineer",
    project="General",
    max_tokens=3000
):
    api_key = os.getenv("GROQ_API_KEY")

    if not api_key:
        raise RuntimeError("GROQ_API_KEY is missing")

    estimated_input = max(1, len(prompt) // 3)

    estimated_cost = (
        estimated_input * INPUT_PRICE / 1_000_000
        + max_tokens * OUTPUT_PRICE / 1_000_000
    )

    if not can_call_api(estimated_cost):
        raise RuntimeError("DAILY API BUDGET EXCEEDED")

    client = Groq(api_key=api_key)

    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {
                "role": "system",
                "content": (
                    "你是專業 IC 設計工程助理。"
                    "不得捏造模擬結果、量測數據或驗證結論。"
                    "資料不足時必須明確標示 NOT VERIFIED。"
                )
            },
            {
                "role": "user",
                "content": prompt
            }
        ],
        max_tokens=max_tokens,
        temperature=0.3
    )

    usage = response.usage

    if usage:
        record_usage(
            agent=agent,
            project=project,
            model=MODEL,
            input_tokens=usage.prompt_tokens,
            output_tokens=usage.completion_tokens,
            input_price_per_million=INPUT_PRICE,
            output_price_per_million=OUTPUT_PRICE
        )

    return response.choices[0].message.content or ""


def manager_summary(prompt, fallback=""):
    try:
        summary = call_groq(
            prompt=prompt,
            agent="Manager",
            project="Management",
            max_tokens=2000
        )

        if not summary.strip():
            return fallback, "LOCAL_FALLBACK"

        return summary, "GROQ"

    except Exception as error:
        print(f"[Manager LLM Warning] {error}")
        return fallback, "LOCAL_FALLBACK"
