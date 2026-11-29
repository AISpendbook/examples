"""Per-request attribution in a FastAPI app.

    pip install "aispendbook[anthropic] @ git+https://github.com/AISpendbook/aispendbook-python" fastapi uvicorn
    export SPENDBOOK_API_KEY=afk_...  SPENDBOOK_ENDPOINT=https://www.aispendbook.com  ANTHROPIC_API_KEY=sk-ant-...
    uvicorn examples.python.fastapi_app:app --reload
    curl -X POST localhost:8000/diet -H 'X-Customer-Id: company_456' -H 'X-User-Id: user_123' \
         -H 'content-type: application/json' -d '{"question": "Is oatmeal healthy?"}'

The middleware opens a ``track`` context for every request. Because attribution lives in a
``contextvars`` context, concurrent requests never see each other's customer/user ids, and every
OpenAI/Anthropic call made while handling the request (in the endpoint, in helpers, in background
asyncio tasks it creates) is attributed to that request.
"""

import os
from contextlib import asynccontextmanager

import anthropic
from fastapi import FastAPI
from pydantic import BaseModel

import spendbook
from spendbook import track

MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-opus-5-5")


@asynccontextmanager
async def lifespan(app: FastAPI):
    spendbook.init()
    spendbook.instrument()
    yield
    spendbook.shutdown(timeout=5)


app = FastAPI(lifespan=lifespan)
claude = anthropic.AsyncAnthropic()


class AttributionMiddleware:
    """Pure ASGI middleware: attribute every request to the caller's customer / user.

    In production derive these from your authenticated session (JWT claims, API key lookup, ...)
    rather than trusting raw headers.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = {k.decode().lower(): v.decode() for k, v in scope.get("headers", [])}
        async with track(
            customer_id=headers.get("x-customer-id"),
            user_id=headers.get("x-user-id"),
            metadata={"route": scope.get("path", "")},
        ):
            await self.app(scope, receive, send)


app.add_middleware(AttributionMiddleware)


class DietRequest(BaseModel):
    question: str


@app.post("/diet")
@track(feature="diet_generation", category="health")  # feature-level tag, merged with request context
async def diet(req: DietRequest) -> dict:
    message = await claude.messages.create(
        model=MODEL,
        max_tokens=512,
        messages=[{"role": "user", "content": req.question}],
    )
    return {"answer": "".join(b.text for b in message.content if b.type == "text")}


@app.post("/summarize")
async def summarize(req: DietRequest) -> dict:
    with track(feature="summarize", workload_type="interactive"):
        message = await claude.messages.create(
            model=MODEL,
            max_tokens=256,
            messages=[{"role": "user", "content": f"Summarize: {req.question}"}],
        )
    return {"summary": "".join(b.text for b in message.content if b.type == "text")}
