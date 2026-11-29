/**
 * Post usage events to the AI Spendbook ingestion API from TypeScript / Node (no dependencies).
 *
 *   export SPENDBOOK_API_KEY=afk_...  SPENDBOOK_ENDPOINT=https://www.aispendbook.com
 *   npx tsx examples/typescript/ingest.ts          # or: node --experimental-strip-types (Node >= 22.6)
 *
 * Requires Node 18+ (global fetch). Token counts must come from the provider's usage object:
 *   - OpenAI chat:   input_tokens = usage.prompt_tokens - usage.prompt_tokens_details.cached_tokens,
 *                    cache_read_tokens = cached_tokens, output_tokens = usage.completion_tokens
 *   - Anthropic:     input_tokens = usage.input_tokens (already uncached),
 *                    cache_read_tokens = usage.cache_read_input_tokens,
 *                    cache_write_tokens = usage.cache_creation_input_tokens
 */
import { randomUUID } from "node:crypto";

export interface IngestEvent {
  event_id: string; // uuid4, generated once per request; reuse it on retries (idempotency)
  occurred_at: string; // ISO-8601 UTC, request start
  completed_at?: string;
  provider: string; // "openai" | "anthropic" | ...
  model?: string; // as returned by the provider response
  request_id?: string;
  input_tokens?: number; // UNCACHED input
  output_tokens?: number;
  cache_read_tokens?: number;
  cache_write_tokens?: number;
  cache_write_1h_tokens?: number; // subset of cache_write_tokens
  other_tokens?: Record<string, number>;
  latency_ms?: number;
  status?: "success" | "error" | "cancelled";
  error_type?: string;
  customer_id?: string;
  end_user_id?: string;
  feature?: string;
  category?: string;
  workload_type?: string;
  project_id?: string;
  organization_ref?: string;
  service_tier?: string;
  streamed?: boolean;
  metadata?: Record<string, string | number | boolean>; // <= 20 keys, values <= 256 chars
  sdk?: { name: string; version: string };
}

export interface IngestResult {
  accepted: number;
  duplicates: number;
  cross_source_duplicates: number;
  rejected: { index: number; event_id: string; reason: string }[];
}

const MAX_EVENTS_PER_REQUEST = 500;

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

/** POST events in chunks of <= 500, retrying 429/5xx/network errors with backoff + jitter. */
export async function sendEvents(
  events: IngestEvent[],
  opts: { apiKey: string; endpoint: string; maxRetryMs?: number },
): Promise<IngestResult> {
  const total: IngestResult = { accepted: 0, duplicates: 0, cross_source_duplicates: 0, rejected: [] };
  const url = `${opts.endpoint.replace(/\/+$/, "")}/api/v1/ingest/batch`;
  for (let i = 0; i < events.length; i += MAX_EVENTS_PER_REQUEST) {
    const chunk = events.slice(i, i + MAX_EVENTS_PER_REQUEST);
    const body = JSON.stringify({ events: chunk }); // same body (same event_ids) on every retry
    const started = Date.now();
    for (let attempt = 0; ; attempt++) {
      let retryAfterMs: number | undefined;
      try {
        const res = await fetch(url, {
          method: "POST",
          headers: { Authorization: `Bearer ${opts.apiKey}`, "Content-Type": "application/json" },
          body,
        });
        if (res.ok) {
          const r = (await res.json()) as IngestResult;
          total.accepted += r.accepted;
          total.duplicates += r.duplicates;
          total.cross_source_duplicates += r.cross_source_duplicates;
          total.rejected.push(...r.rejected.map((x) => ({ ...x, index: x.index + i })));
          break;
        }
        if (res.status !== 429 && res.status < 500) {
          throw new Error(`ingestion failed: HTTP ${res.status} ${await res.text()}`); // not retryable
        }
        const ra = Number(res.headers.get("retry-after"));
        retryAfterMs = Number.isFinite(ra) && ra > 0 ? ra * 1000 : undefined;
      } catch (err) {
        if (err instanceof Error && err.message.startsWith("ingestion failed")) throw err;
        // network error: fall through to retry
      }
      const backoff = Math.min(30_000, 500 * 2 ** attempt);
      const delay = Math.max(retryAfterMs ?? 0, backoff / 2 + Math.random() * (backoff / 2));
      if (Date.now() - started + delay > (opts.maxRetryMs ?? 60_000)) {
        throw new Error("ingestion failed: retry budget exhausted");
      }
      await sleep(delay);
    }
  }
  return total;
}

async function main(): Promise<void> {
  const apiKey = process.env.SPENDBOOK_API_KEY;
  const endpoint = process.env.SPENDBOOK_ENDPOINT;
  if (!apiKey || !endpoint) {
    console.error("Set SPENDBOOK_API_KEY and SPENDBOOK_ENDPOINT");
    process.exit(1);
  }
  const start = new Date();
  // ... call your provider here and read its usage object ...
  const end = new Date(start.getTime() + 840);
  const event: IngestEvent = {
    event_id: randomUUID(),
    occurred_at: start.toISOString(),
    completed_at: end.toISOString(),
    provider: "anthropic",
    model: "claude-opus-5-5",
    request_id: "req_011CExample",
    input_tokens: 1200,
    output_tokens: 350,
    cache_read_tokens: 4000,
    cache_write_tokens: 0,
    latency_ms: end.getTime() - start.getTime(),
    status: "success",
    customer_id: "company_456",
    end_user_id: "user_123",
    feature: "diet_generation",
    category: "health",
    streamed: false,
    metadata: { plan: "pro" },
    sdk: { name: "spendbook-typescript-example", version: "0.1.0" },
  };
  const result = await sendEvents([event], { apiKey, endpoint });
  console.log(result);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
