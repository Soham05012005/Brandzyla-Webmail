export type LocalRecord<T> = {
  key: string;
  defaults: T;
  validate: (data: unknown) => T | null;
};

export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export function readLocalValue(key: string) {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return undefined;
  }
}

export function decodeLocalRecord<T>({ defaults, validate }: LocalRecord<T>, raw: string | null | undefined) {
  if (raw === undefined) return { value: defaults, issue: "Saved data couldn’t be read. Showing defaults.", writable: false };
  if (raw === null) return { value: defaults, issue: "", writable: true };
  try {
    const envelope: unknown = JSON.parse(raw);
    if (isRecord(envelope) && "version" in envelope && envelope.version !== 1) {
      return { value: defaults, issue: "Saved data uses an unsupported version. The original data is preserved.", writable: false };
    }
    const value = isRecord(envelope) && envelope.version === 1 ? validate(envelope.data) : null;
    if (value !== null) return { value, issue: "", writable: true };
  } catch {
    return { value: defaults, issue: "Saved data couldn’t be read. Showing defaults.", writable: true };
  }
  return { value: defaults, issue: "Saved data is invalid. Showing defaults.", writable: true };
}

export const localRecordChanged = "brandzyla:local-record-changed";

export function writeLocalRecord<T>({ key }: LocalRecord<T>, data: T) {
  window.localStorage.setItem(key, JSON.stringify({ version: 1, data }));
  window.dispatchEvent(new CustomEvent<string>(localRecordChanged, { detail: key }));
}
