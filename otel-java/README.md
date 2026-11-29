# OpenTelemetry GenAI spans from Java or Kotlin

A minimal Java program that sends one OpenTelemetry GenAI span to the AI Spendbook OTLP/HTTP
receiver. Use it as a recipe when your JVM service calls a model provider and you want its token
usage attributed to a customer and a feature, without a language SDK.

## Prerequisites

- JDK 17 or newer
- Gradle 8.5 or newer (`gradle` on your PATH; no wrapper is checked in)
- An AI Spendbook ingestion key (`afk_...`), created under Settings, Ingestion keys

## Environment variables

| Variable | Required | Meaning |
| --- | --- | --- |
| `SPENDBOOK_ENDPOINT` | yes | Base URL of the AI Spendbook API, for example `https://www.aispendbook.com` |
| `SPENDBOOK_API_KEY` | yes | Ingestion key, sent as `Authorization: Bearer <key>` |
| `SPENDBOOK_ENVIRONMENT` | no | Sent as the `deployment.environment.name` resource attribute |
| `OTEL_SERVICE_NAME` | no | `service.name` resource attribute (default `otel-java-example`) |

The program posts to `$SPENDBOOK_ENDPOINT/api/v1/ingest/otlp/v1/traces` (OTLP/HTTP, protobuf).

## Run

```sh
export SPENDBOOK_ENDPOINT=https://www.aispendbook.com
export SPENDBOOK_API_KEY=afk_...
gradle run
```

A JVM shutdown hook calls `SdkTracerProvider.shutdown()`, which flushes the batch processor. Do the
same in your own service, or spans still in the batch are lost.

## Kotlin

The same OpenTelemetry API works from Kotlin unchanged:

```kotlin
val span = tracer.spanBuilder("chat $model")
    .setSpanKind(SpanKind.CLIENT)
    .setAttribute("gen_ai.operation.name", "chat")
    .setAttribute("gen_ai.provider.name", "openai")
    .setAttribute("gen_ai.request.model", model)
    .setAttribute("gen_ai.usage.input_tokens", usage.inputTokens)
    .setAttribute("gen_ai.usage.output_tokens", usage.outputTokens)
    .setAttribute("spendbook.customer_id", customerId)
    .setAttribute("spendbook.feature", "diet_generation")
    .startSpan()
span.end()
```

Add `kotlin("jvm")` to the `plugins` block of `build.gradle.kts` and keep the same dependencies.

## Attributes the receiver reads

| Attribute | Where | Becomes |
| --- | --- | --- |
| `gen_ai.provider.name` (or `gen_ai.system`) | span | provider (lowercased) |
| `gen_ai.response.model`, else `gen_ai.request.model` | span | model |
| `gen_ai.usage.input_tokens` | span | input tokens, INCLUDING cached tokens; the receiver subtracts the cache counts |
| `gen_ai.usage.output_tokens` | span | output tokens |
| `gen_ai.usage.cache_read.input_tokens` | span | cache read tokens |
| `gen_ai.usage.cache_write.input_tokens` | span | cache write tokens |
| `gen_ai.usage.reasoning.output_tokens` | span | reasoning tokens (a sub-count of output, not added to it) |
| `gen_ai.response.id` | span | request id |
| `spendbook.customer_id`, `spendbook.feature` | span or resource | customer and feature attribution |
| `spendbook.end_user_id` (or `user.id`), `spendbook.project_id`, `spendbook.run_id`, `spendbook.category`, `spendbook.workload_type`, `spendbook.organization_ref` | span or resource | further attribution |
| `session.id` (or `gen_ai.conversation.id`) | span or resource | session id |
| `deployment.environment.name` | resource | environment |

Span status ERROR is recorded as an error event, with `error.type` as the error type. The event id
is `otlp:<traceId>:<spanId>`, so a re-sent span is counted once.

## Limits

- Only spans with at least one `gen_ai.*` or `llm.*` attribute are read. Agent, workflow, tool and
  chain wrapper spans are ignored so usage is not counted twice.
- Per-modality token counts (audio, image) and the one-hour cache write split are not mapped.
- Usage from OTLP is telemetry: cost is an estimate from the price table, kept separate from billed
  provider cost.
- This recipe sets the attributes by hand from your provider client's response. JVM
  instrumentation libraries that follow the OTel GenAI conventions work with the same endpoint,
  but each one must be checked for the attribute names above.
