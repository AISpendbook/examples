"""Track Google Gemini usage with the AI Spendbook SDK.

pip install "aispendbook[google] @ git+https://github.com/AISpendbook/aispendbook-python"
export SPENDBOOK_API_KEY=afk_...  SPENDBOOK_ENDPOINT=https://www.aispendbook.com  GOOGLE_API_KEY=...
python examples/python/basic_gemini.py
"""

import asyncio
import os

from google import genai
from google.genai import types

import spendbook
from spendbook import track

MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")

spendbook.init()  # reads SPENDBOOK_API_KEY / SPENDBOOK_ENDPOINT
spendbook.instrument()  # patches google-genai (and openai / anthropic if installed)

client = genai.Client()  # reads GOOGLE_API_KEY (or GEMINI_API_KEY)
CONFIG = types.GenerateContentConfig(system_instruction="You are a registered dietitian. Answer concisely.")


def diet_generation(question: str) -> str:
    response = client.models.generate_content(model=MODEL, contents=question, config=CONFIG)
    # Recorded: prompt tokens minus cached tokens as input, cached tokens as cache reads, and
    # candidate plus thinking tokens as output, with response_id as the request id.
    return response.text or ""


def streamed_answer(question: str) -> str:
    # Usage is taken from the last chunk that carries usage_metadata (normally the final one) and
    # recorded when the stream ends, or as "cancelled" if you stop early.
    parts = []
    for chunk in client.models.generate_content_stream(model=MODEL, contents=question, config=CONFIG):
        print(chunk.text or "", end="", flush=True)
        parts.append(chunk.text or "")
    print()
    return "".join(parts)


async def concurrent_answers(questions: list) -> list:
    # Each task keeps its own attribution (contextvars), so concurrent requests never mix.
    async def one(customer_id: str, question: str) -> str:
        async with track(customer_id=customer_id, feature="diet_generation"):
            response = await client.aio.models.generate_content(model=MODEL, contents=question, config=CONFIG)
            return response.text or ""

    return await asyncio.gather(*(one(f"company_{i}", q) for i, q in enumerate(questions)))


if __name__ == "__main__":
    with track(user_id="user_123", customer_id="company_456", feature="diet_generation", category="health"):
        print(diet_generation("Is oatmeal a good breakfast?"))
        with track(feature="diet_chat"):  # nested: overrides feature, keeps user/customer
            streamed_answer("Give me three high-fiber snacks.")
    print(asyncio.run(concurrent_answers(["Are eggs healthy?", "Is rice gluten free?"])))
    spendbook.shutdown()  # flush queued events before exit
