// Command otel-go emits one OpenTelemetry GenAI span to the AI Spendbook OTLP/HTTP receiver.
//
// Configuration (environment variables, nothing is hardcoded):
//
//	SPENDBOOK_ENDPOINT  base URL of the AI Spendbook API, e.g. https://www.aispendbook.com
//	SPENDBOOK_API_KEY   ingestion key (afk_...)
//	SPENDBOOK_ENVIRONMENT  optional deployment.environment.name resource attribute
//
// In a real service, set the span attributes from your provider client's response
// instead of the example values below.
package main

import (
	"context"
	"fmt"
	"log"
	"os"
	"strings"
	"time"

	"go.opentelemetry.io/otel/attribute"
	"go.opentelemetry.io/otel/exporters/otlp/otlptrace/otlptracehttp"
	"go.opentelemetry.io/otel/sdk/resource"
	sdktrace "go.opentelemetry.io/otel/sdk/trace"
	"go.opentelemetry.io/otel/trace"
)

// tracesPath is the AI Spendbook OTLP/HTTP traces route, appended to SPENDBOOK_ENDPOINT.
const tracesPath = "/api/v1/ingest/otlp/v1/traces"

// Config holds the values read from the environment.
type Config struct {
	Endpoint    string
	APIKey      string
	Environment string
	ServiceName string
}

// ConfigSource loads a Config. EnvConfigSource is the implementation used by main.
type ConfigSource interface {
	Load() (Config, error)
}

// EnvConfigSource reads Config from environment variables.
type EnvConfigSource struct{}

// Load implements ConfigSource.
func (EnvConfigSource) Load() (Config, error) {
	cfg := Config{
		Endpoint:    strings.TrimRight(os.Getenv("SPENDBOOK_ENDPOINT"), "/"),
		APIKey:      os.Getenv("SPENDBOOK_API_KEY"),
		Environment: os.Getenv("SPENDBOOK_ENVIRONMENT"),
		ServiceName: os.Getenv("OTEL_SERVICE_NAME"),
	}
	if cfg.Endpoint == "" || cfg.APIKey == "" {
		return cfg, fmt.Errorf("SPENDBOOK_ENDPOINT and SPENDBOOK_API_KEY must be set")
	}
	if cfg.ServiceName == "" {
		cfg.ServiceName = "otel-go-example"
	}
	return cfg, nil
}

// LLMCall is the usage of one model request, as your provider client reports it.
type LLMCall struct {
	Provider         string // gen_ai.provider.name: openai, anthropic, gcp.gemini, aws.bedrock, ...
	RequestModel     string
	ResponseModel    string
	ResponseID       string
	InputTokens      int64 // INCLUDING cached tokens (OTel GenAI convention); the receiver subtracts cache counts
	OutputTokens     int64
	CacheReadTokens  int64
	CacheWriteTokens int64
	CustomerID       string
	Feature          string
}

// SpanRecorder records one LLMCall as a GenAI span.
type SpanRecorder interface {
	Record(ctx context.Context, call LLMCall, start, end time.Time)
}

// OTelSpanRecorder is the OpenTelemetry implementation of SpanRecorder.
type OTelSpanRecorder struct {
	Tracer trace.Tracer
}

// Record implements SpanRecorder.
func (r OTelSpanRecorder) Record(ctx context.Context, call LLMCall, start, end time.Time) {
	_, span := r.Tracer.Start(ctx, "chat "+call.RequestModel,
		trace.WithSpanKind(trace.SpanKindClient),
		trace.WithTimestamp(start),
		trace.WithAttributes(
			attribute.String("gen_ai.operation.name", "chat"),
			attribute.String("gen_ai.provider.name", call.Provider),
			attribute.String("gen_ai.request.model", call.RequestModel),
			attribute.String("gen_ai.response.model", call.ResponseModel),
			attribute.String("gen_ai.response.id", call.ResponseID),
			attribute.Int64("gen_ai.usage.input_tokens", call.InputTokens),
			attribute.Int64("gen_ai.usage.output_tokens", call.OutputTokens),
			attribute.Int64("gen_ai.usage.cache_read.input_tokens", call.CacheReadTokens),
			attribute.Int64("gen_ai.usage.cache_write.input_tokens", call.CacheWriteTokens),
			attribute.String("spendbook.customer_id", call.CustomerID),
			attribute.String("spendbook.feature", call.Feature),
		))
	span.End(trace.WithTimestamp(end))
}

func newTracerProvider(ctx context.Context, cfg Config) (*sdktrace.TracerProvider, error) {
	exporter, err := otlptracehttp.New(ctx,
		otlptracehttp.WithEndpointURL(cfg.Endpoint+tracesPath),
		otlptracehttp.WithHeaders(map[string]string{"Authorization": "Bearer " + cfg.APIKey}),
	)
	if err != nil {
		return nil, err
	}
	attrs := []attribute.KeyValue{attribute.String("service.name", cfg.ServiceName)}
	if cfg.Environment != "" {
		attrs = append(attrs, attribute.String("deployment.environment.name", cfg.Environment))
	}
	return sdktrace.NewTracerProvider(
		sdktrace.WithBatcher(exporter),
		sdktrace.WithResource(resource.NewSchemaless(attrs...)),
	), nil
}

func main() {
	ctx := context.Background()
	cfg, err := EnvConfigSource{}.Load()
	if err != nil {
		log.Fatal(err)
	}
	tp, err := newTracerProvider(ctx, cfg)
	if err != nil {
		log.Fatal(err)
	}
	// Shutdown flushes the batch exporter; always run it before the process exits.
	defer func() {
		shutdownCtx, cancel := context.WithTimeout(ctx, 10*time.Second)
		defer cancel()
		if err := tp.Shutdown(shutdownCtx); err != nil {
			log.Printf("flush failed: %v", err)
		}
	}()

	var recorder SpanRecorder = OTelSpanRecorder{Tracer: tp.Tracer("aispendbook-example")}
	end := time.Now()
	recorder.Record(ctx, LLMCall{
		Provider:         "openai",
		RequestModel:     "gpt-4o-mini",
		ResponseModel:    "gpt-4o-mini-2024-07-18",
		ResponseID:       fmt.Sprintf("example-%d", end.UnixNano()),
		InputTokens:      1200,
		OutputTokens:     300,
		CacheReadTokens:  1000,
		CacheWriteTokens: 0,
		CustomerID:       "company_456",
		Feature:          "diet_generation",
	}, end.Add(-850*time.Millisecond), end)
	log.Println("span recorded; flushing")
}
