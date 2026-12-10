import { cleanSuggestion, type SuggestRequest } from "./text";

export interface SuggestionProvider {
  suggest(request: SuggestRequest, signal: AbortSignal): Promise<string | null>;
}

/** Calls the same-origin proxy. Every failure is "no suggestion"; Smart Compose never surfaces errors. */
export const httpProvider: SuggestionProvider = {
  async suggest({ prefix, subject, maxWords }, signal) {
    try {
      const response = await fetch("/api/compose/suggest", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ prefix, subject, max_words: maxWords }),
        cache: "no-store",
        signal,
      });
      if (!response.ok) return null;
      const body: unknown = await response.json();
      const suggestion = typeof body === "object" && body !== null ? (body as { suggestion?: unknown }).suggestion : null;
      return cleanSuggestion(suggestion, prefix);
    } catch {
      return null;
    }
  },
};
