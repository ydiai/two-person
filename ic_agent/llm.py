import os
import anthropic

from ic_agent.usage import record_usage
from ic_agent.budget import can_call_api


MODEL = os.getenv(
    "ANTHROPIC_MODEL",
    "claude-sonnet-4-5"
)

# 請依實際使用模型的官方價格設定，單位 USD / 1M tokens。
INPUT_PRICE = float(os.getenv("INPUT_PRICE_PER_MILLION", "3.0"))
OUTPUT_PRICE = float(os.getenv("OUTPUT_PRICE_PER_MILLION", "15.0"))


def call_groq(
    prompt,
    agent="Engineer",
    project="General",
    max_tokens=3000,
    system_prompt=None
):
    estimated_cost = (
        max_tokens * OUTPUT_PRICE / 1_000_000
        + 3000 * INPUT_PRICE / 1_000_000
    )

    if not can_call_api(estimated_cost):
        raise RuntimeError(
            "DAILY API BUDGET EXCEEDED. API call blocked."
        )

    client = anthropic.Anthropic(
        api_key=os.environ["ANTHROPIC_API_KEY"]
    )

    response = client.messages.create(
        model=MODEL,
        max_tokens=max_tokens,
        messages=[
            {"role": "user", "content": prompt}
        ]
    )

    usage = response.usage

    record_usage(
        agent=agent,
        project=project,
        model=MODEL,
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        input_price_per_million=INPUT_PRICE,
        output_price_per_million=OUTPUT_PRICE
    )

    return "\n".join(
        block.text
        for block in response.content
        if block.type == "text"
    )
