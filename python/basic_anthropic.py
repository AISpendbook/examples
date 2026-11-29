"""Track Anthropic (Claude) usage with the AI Spendbook SDK.

pip install "aispendbook[anthropic] @ git+https://github.com/AISpendbook/aispendbook-python"
export SPENDBOOK_API_KEY=afk_...  SPENDBOOK_ENDPOINT=https://www.aispendbook.com  ANTHROPIC_API_KEY=sk-ant-...
python examples/python/basic_anthropic.py
"""

import os

import anthropic

import spendbook
from spendbook import track

MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-opus-5-5")

spendbook.init()
spendbook.instrument()

client = anthropic.Anthropic()

SYSTEM = [
    {
        "type": "text",
        "text": "You are a registered dietitian. Answer concisely. " * 50,
        # Prompt caching: cache writes/reads are reported as cache_write_tokens / cache_read_tokens.
        "cache_control": {"type": "ephemeral"},
    }
]


def diet_generation(question: str) -> str:
    message = client.messages.create(
        model=MODEL,
        max_tokens=512,
        system=SYSTEM,
        messages=[{"role": "user", "content": question}],
    )
    return "".join(block.text for block in message.content if block.type == "text")


def streamed_answer(question: str) -> str:
    # Usage is recorded when the stream finishes (or as "cancelled" if you stop early).
    with client.messages.stream(
        model=MODEL,
        max_tokens=512,
        messages=[{"role": "user", "content": question}],
    ) as stream:
        for text in stream.text_stream:
            print(text, end="", flush=True)
        print()
        return stream.get_final_text()


if __name__ == "__main__":
    with track(user_id="user_123", customer_id="company_456", feature="diet_generation", category="health"):
        print(diet_generation("Is oatmeal a good breakfast?"))
        print(diet_generation("And with berries?"))  # second call should read from the prompt cache
        with track(feature="diet_chat"):  # nested: overrides feature, keeps user/customer
            streamed_answer("Give me three high-fiber snacks.")

    spendbook.shutdown()
