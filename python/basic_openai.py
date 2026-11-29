"""Track OpenAI usage with the AI Spendbook SDK.

pip install "aispendbook[openai] @ git+https://github.com/AISpendbook/aispendbook-python"
export SPENDBOOK_API_KEY=afk_...  SPENDBOOK_ENDPOINT=https://www.aispendbook.com  OPENAI_API_KEY=sk-...
python examples/python/basic_openai.py
"""

import os

from openai import OpenAI

import spendbook
from spendbook import track

MODEL = os.environ.get("OPENAI_MODEL", "gpt-5-mini")

spendbook.init()  # reads SPENDBOOK_API_KEY / SPENDBOOK_ENDPOINT
# openai_include_usage=True adds stream_options={"include_usage": True} to streamed chat requests
# that don't set it, so streamed token usage can be recorded (opt-in: it changes the request).
spendbook.instrument(openai_include_usage=True)

client = OpenAI()


@track(feature="meal_plan", category="health")
def generate_meal_plan(goal: str) -> str:
    completion = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": f"Write a one-day meal plan for: {goal}"}],
    )
    return completion.choices[0].message.content or ""


def stream_tip() -> str:
    parts = []
    stream = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": "One short hydration tip."}],
        stream=True,
    )
    for chunk in stream:
        if chunk.choices and chunk.choices[0].delta.content:  # final usage chunk has no choices
            parts.append(chunk.choices[0].delta.content)
    return "".join(parts)


def summarize_with_responses_api(text: str) -> str:
    response = client.responses.create(model=MODEL, input=f"Summarize in one sentence: {text}")
    return response.output_text


if __name__ == "__main__":
    with track(user_id="user_123", customer_id="company_456"):
        plan = generate_meal_plan("high-protein vegetarian")
        print(plan[:200])
        with track(feature="tips"):
            print(stream_tip())
        with track(feature="summaries", workload_type="batch"):
            print(summarize_with_responses_api(plan))

    spendbook.shutdown()  # flush before exit (an atexit hook also flushes with a short timeout)
