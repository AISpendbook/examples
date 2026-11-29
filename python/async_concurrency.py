"""Concurrent requests keep their own attribution (asyncio tasks and threads).

pip install "aispendbook[openai,anthropic]"
export SPENDBOOK_API_KEY=afk_...  SPENDBOOK_ENDPOINT=...  OPENAI_API_KEY=...  ANTHROPIC_API_KEY=...
python examples/python/async_concurrency.py
"""

import asyncio
import contextvars
import os
from concurrent.futures import ThreadPoolExecutor

import anthropic
import openai

import spendbook
from spendbook import track

OPENAI_MODEL = os.environ.get("OPENAI_MODEL", "gpt-5-mini")
ANTHROPIC_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-opus-5-5")

spendbook.init()
spendbook.instrument()


async def handle_customer(oai: openai.AsyncOpenAI, claude: anthropic.AsyncAnthropic, customer: str) -> None:
    # Each task created by asyncio.gather gets a copy of the context -> isolated attribution.
    async with track(customer_id=customer, feature="support_reply"):
        await oai.chat.completions.create(
            model=OPENAI_MODEL, messages=[{"role": "user", "content": f"Greet {customer} in 5 words."}]
        )
        await claude.messages.create(
            model=ANTHROPIC_MODEL, max_tokens=64, messages=[{"role": "user", "content": "Say thanks briefly."}]
        )


async def main_async() -> None:
    oai, claude = openai.AsyncOpenAI(), anthropic.AsyncAnthropic()
    await asyncio.gather(*(handle_customer(oai, claude, f"company_{i}") for i in range(5)))


def threaded() -> None:
    client = anthropic.Anthropic()

    def job(customer: str) -> None:
        with track(customer_id=customer, feature="nightly_digest", workload_type="batch"):
            client.messages.create(
                model=ANTHROPIC_MODEL, max_tokens=64, messages=[{"role": "user", "content": "One-line digest."}]
            )

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(job, [f"company_{i}" for i in range(4)]))

    # Threads start with an EMPTY context. To carry the caller's attribution into a worker thread,
    # run the function inside a copy of the current context:
    with track(customer_id="company_parent"), ThreadPoolExecutor(1) as pool:
        ctx = contextvars.copy_context()
        pool.submit(ctx.run, job, "company_parent").result()


if __name__ == "__main__":
    asyncio.run(main_async())
    threaded()
    spendbook.shutdown()
