# AI Spendbook examples

Small, runnable programs that send AI usage to [AI Spendbook](https://www.aispendbook.com), the FP&A tool for AI spend.

| Folder | What it shows |
|---|---|
| [`python/`](python) | The Python SDK with OpenAI, Anthropic and Gemini, a FastAPI app, concurrency, and manual records |
| [`typescript/`](typescript) | Sending usage events from TypeScript |
| [`otel-go/`](otel-go) | OpenTelemetry `gen_ai` spans from Go to the AI Spendbook OTLP endpoint |
| [`otel-java/`](otel-java) | The same from Java or Kotlin |

Each example reads `SPENDBOOK_ENDPOINT` (`https://www.aispendbook.com`) and an ingestion key you create in the app under Settings, API keys.

SDKs: [aispendbook-python](https://github.com/AISpendbook/aispendbook-python) and [aispendbook-node](https://github.com/AISpendbook/aispendbook-node). Docs: <https://www.aispendbook.com/docs>.

MIT licensed.
