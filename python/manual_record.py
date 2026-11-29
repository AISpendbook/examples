"""Record usage for providers the SDK does not auto-instrument (Gemini, Mistral, Bedrock, self-hosted...).

    pip install "aispendbook @ git+https://github.com/AISpendbook/aispendbook-python"
    export SPENDBOOK_API_KEY=afk_...  SPENDBOOK_ENDPOINT=https://www.aispendbook.com
    python examples/python/manual_record.py

Pass the token counts your provider reports in its response; never estimate them.
"""

import time
from datetime import datetime, timezone

import spendbook
from spendbook import track

spendbook.init()


def call_my_provider(prompt: str) -> dict:
    """Stand-in for a real provider call; returns the provider's usage block."""
    time.sleep(0.05)
    return {
        "model": "mistral-large-2411",
        "id": "req_123",
        "usage": {"prompt_tokens": 412, "completion_tokens": 128, "cached_tokens": 0},
        "text": "...",
    }


def generate(prompt: str) -> str:
    started = datetime.now(timezone.utc)
    t0 = time.perf_counter()
    status, error_type, result = "success", None, None
    try:
        result = call_my_provider(prompt)
        return result["text"]
    except Exception as exc:
        status, error_type = "error", type(exc).__name__
        raise
    finally:
        usage = (result or {}).get("usage", {})
        spendbook.record(
            provider="mistral",
            model=(result or {}).get("model", "mistral-large-2411"),
            request_id=(result or {}).get("id"),
            input_tokens=usage.get("prompt_tokens", 0) - usage.get("cached_tokens", 0),  # UNCACHED input
            cache_read_tokens=usage.get("cached_tokens", 0),
            output_tokens=usage.get("completion_tokens", 0),
            occurred_at=started,
            latency_ms=(time.perf_counter() - t0) * 1000,
            status=status,
            error_type=error_type,
            metadata={"region": "eu-west-1"},
        )


if __name__ == "__main__":
    # Attribution from the surrounding track() context is applied; explicit arguments win.
    with track(user_id="user_123", customer_id="company_456", feature="contract_review", category="legal"):
        generate("Review this clause ...")
    print("flushed:", spendbook.flush(timeout=10))
    print("stats:", spendbook.get_client().stats if spendbook.get_client() else {})
    spendbook.shutdown()
