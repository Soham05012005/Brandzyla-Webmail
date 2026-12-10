// Pure helpers shared by the browser hook and the proxy route. No DOM access here.
export const maxPrefix = 1000;
export const maxSubject = 200;
export const defaultWords = 6;
export const maxSuggestion = 120;

export type SuggestRequest = { prefix: string; subject: string | null; maxWords: number };

/** A suggestion needs at least one real word before the caret. */
export const hasWord = (prefix: string) => /[\p{L}\p{N}]/u.test(prefix);

/** Accepts only a single plain-text line; anything else is treated as "no suggestion". */
export function cleanSuggestion(raw: unknown, prefix = ""): string | null {
  if (typeof raw !== "string" || raw.length > maxSuggestion) return null;
  if (/[\r\n\u2028\u2029\u0000-\u0008\u000b\u000c\u000e-\u001f]/.test(raw)) return null;
  const text = /\s$/.test(prefix) ? raw.trimStart() : raw;
  return text.trim() ? text : null;
}

/** The part of a ghost left after the user typed `typed`, or null when the typed text does not match it. */
export function consumeGhost(ghost: string, typed: string): string | null {
  return typed && ghost.startsWith(typed) ? ghost.slice(typed.length) : null;
}
