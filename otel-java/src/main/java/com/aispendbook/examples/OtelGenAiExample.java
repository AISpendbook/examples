package com.aispendbook.examples;

import io.opentelemetry.api.common.AttributeKey;
import io.opentelemetry.api.common.Attributes;
import io.opentelemetry.api.trace.Span;
import io.opentelemetry.api.trace.SpanKind;
import io.opentelemetry.api.trace.Tracer;
import io.opentelemetry.exporter.otlp.http.trace.OtlpHttpSpanExporter;
import io.opentelemetry.sdk.resources.Resource;
import io.opentelemetry.sdk.trace.SdkTracerProvider;
import io.opentelemetry.sdk.trace.export.BatchSpanProcessor;
import java.time.Instant;
import java.util.concurrent.TimeUnit;

/**
 * Emits one OpenTelemetry GenAI span to the AI Spendbook OTLP/HTTP receiver.
 *
 * <p>Configuration comes from environment variables, nothing is hardcoded: SPENDBOOK_ENDPOINT
 * (base URL of the API), SPENDBOOK_API_KEY (ingestion key, afk_...), optional
 * SPENDBOOK_ENVIRONMENT and OTEL_SERVICE_NAME. In a real service, fill {@link LlmCall} from your
 * provider client's response instead of the example values in {@link #main}.
 */
public final class OtelGenAiExample {

  /** The AI Spendbook OTLP/HTTP traces route, appended to SPENDBOOK_ENDPOINT. */
  static final String TRACES_PATH = "/api/v1/ingest/otlp/v1/traces";

  /** Values read from the environment. */
  record Config(String endpoint, String apiKey, String environment, String serviceName) {}

  /** Loads a Config. {@link EnvConfigSource} is the implementation used by main. */
  interface ConfigSource {
    Config load();
  }

  /** Reads Config from environment variables. */
  static final class EnvConfigSource implements ConfigSource {
    @Override
    public Config load() {
      String endpoint = System.getenv("SPENDBOOK_ENDPOINT");
      String apiKey = System.getenv("SPENDBOOK_API_KEY");
      if (endpoint == null || endpoint.isBlank() || apiKey == null || apiKey.isBlank()) {
        throw new IllegalStateException("SPENDBOOK_ENDPOINT and SPENDBOOK_API_KEY must be set");
      }
      String service = System.getenv("OTEL_SERVICE_NAME");
      return new Config(
          endpoint.replaceAll("/+$", ""),
          apiKey,
          System.getenv("SPENDBOOK_ENVIRONMENT"),
          service == null || service.isBlank() ? "otel-java-example" : service);
    }
  }

  /**
   * Usage of one model request. inputTokens INCLUDES cached tokens (OTel GenAI convention); the
   * receiver subtracts the cache counts.
   */
  record LlmCall(
      String provider,
      String requestModel,
      String responseModel,
      String responseId,
      long inputTokens,
      long outputTokens,
      long cacheReadTokens,
      long cacheWriteTokens,
      String customerId,
      String feature) {}

  /** Records one LlmCall as a GenAI span. */
  interface SpanRecorder {
    void record(LlmCall call, Instant start, Instant end);
  }

  /** The OpenTelemetry implementation of SpanRecorder. */
  static final class OtelSpanRecorder implements SpanRecorder {
    private final Tracer tracer;

    OtelSpanRecorder(Tracer tracer) {
      this.tracer = tracer;
    }

    @Override
    public void record(LlmCall call, Instant start, Instant end) {
      Span span =
          tracer
              .spanBuilder("chat " + call.requestModel())
              .setSpanKind(SpanKind.CLIENT)
              .setStartTimestamp(start)
              .setAttribute("gen_ai.operation.name", "chat")
              .setAttribute("gen_ai.provider.name", call.provider())
              .setAttribute("gen_ai.request.model", call.requestModel())
              .setAttribute("gen_ai.response.model", call.responseModel())
              .setAttribute("gen_ai.response.id", call.responseId())
              .setAttribute("gen_ai.usage.input_tokens", call.inputTokens())
              .setAttribute("gen_ai.usage.output_tokens", call.outputTokens())
              .setAttribute("gen_ai.usage.cache_read.input_tokens", call.cacheReadTokens())
              .setAttribute("gen_ai.usage.cache_write.input_tokens", call.cacheWriteTokens())
              .setAttribute("spendbook.customer_id", call.customerId())
              .setAttribute("spendbook.feature", call.feature())
              .startSpan();
      span.end(end);
    }
  }

  static SdkTracerProvider tracerProvider(Config cfg) {
    OtlpHttpSpanExporter exporter =
        OtlpHttpSpanExporter.builder()
            .setEndpoint(cfg.endpoint() + TRACES_PATH)
            .addHeader("Authorization", "Bearer " + cfg.apiKey())
            .build();
    var attrs = Attributes.builder().put(AttributeKey.stringKey("service.name"), cfg.serviceName());
    if (cfg.environment() != null && !cfg.environment().isBlank()) {
      attrs.put(AttributeKey.stringKey("deployment.environment.name"), cfg.environment());
    }
    return SdkTracerProvider.builder()
        .addSpanProcessor(BatchSpanProcessor.builder(exporter).build())
        .setResource(Resource.create(attrs.build()))
        .build();
  }

  public static void main(String[] args) {
    Config cfg = new EnvConfigSource().load();
    SdkTracerProvider provider = tracerProvider(cfg);
    // shutdown() flushes the batch processor; always run it before the JVM exits.
    Runtime.getRuntime()
        .addShutdownHook(new Thread(() -> provider.shutdown().join(10, TimeUnit.SECONDS)));

    SpanRecorder recorder = new OtelSpanRecorder(provider.get("aispendbook-example"));
    Instant end = Instant.now();
    recorder.record(
        new LlmCall(
            "anthropic",
            "claude-sonnet-4-5",
            "claude-sonnet-4-5",
            "example-" + end.toEpochMilli(),
            1200,
            300,
            1000,
            0,
            "company_456",
            "diet_generation"),
        end.minusMillis(850),
        end);
    System.out.println("span recorded; flushing");
  }
}
