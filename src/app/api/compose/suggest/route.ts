import { maxPrefix, maxSubject, maxSuggestion, defaultWords } from "@/features/compose-assist/text";

// Smart Compose proxy. The browser never sees the service URL or key. Anything that goes wrong
// (not configured, timeout, service error, odd response) is "no suggestion", never an error.
// Prefix, subject and suggestion are never logged or stored here.
const headers = { "Cache-Control": "no-store" };
const none = () => Response.json({ suggestion: null }, { headers });

export async function POST(request: Request) {
  const base = process.env.COMPOSE_ASSIST_URL;
  const key = process.env.COMPOSE_ASSIST_API_KEY;
  if (!base || !key) return none();

  let prefix: string;
  let subject: string | null;
  let maxWords: number;
  try {
    const raw = await request.text();
    if (raw.length > 8 * 1024) return none();
    const body: unknown = JSON.parse(raw);
    if (typeof body !== "object" || body === null) return none();
    const input = body as { prefix?: unknown; subject?: unknown; max_words?: unknown };
    if (typeof input.prefix !== "string" || !input.prefix.trim()) return none();
    prefix = input.prefix.slice(-maxPrefix);
    subject = typeof input.subject === "string" && input.subject.trim() ? input.subject.slice(0, maxSubject) : null;
    const words = typeof input.max_words === "number" && Number.isFinite(input.max_words) ? Math.round(input.max_words) : defaultWords;
    maxWords = Math.min(10, Math.max(1, words));
  } catch {
    return none();
  }

  try {
    const url = new URL("v1/suggest", base.endsWith("/") ? base : base + "/");
    if (url.protocol !== "http:" && url.protocol !== "https:") return none();
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-API-Key": key },
      body: JSON.stringify({ prefix, subject, max_words: maxWords }),
      cache: "no-store",
      signal: AbortSignal.any([request.signal, AbortSignal.timeout(400)]),
    });
    if (!response.ok) return none();
    const result: unknown = await response.json();
    if (typeof result !== "object" || result === null) return none();
    const { suggestion, score, model_version: version } = result as Record<string, unknown>;
    if (typeof suggestion !== "string" || !suggestion.trim() || suggestion.length > maxSuggestion || /[\r\n]/.test(suggestion)) return none();
    return Response.json({
      suggestion,
      score: typeof score === "number" && Number.isFinite(score) ? score : null,
      model_version: typeof version === "string" ? version.slice(0, 80) : null,
    }, { headers });
  } catch {
    return none();
  }
}
