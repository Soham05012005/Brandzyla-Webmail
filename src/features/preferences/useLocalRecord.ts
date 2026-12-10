import { useCallback, useMemo, useState, useSyncExternalStore } from "react";
import { decodeLocalRecord, localRecordChanged, readLocalValue, writeLocalRecord, type LocalRecord } from "./localRecord";

const serverValue = () => null;

export function useLocalRecord<T>(record: LocalRecord<T>) {
  const { key, defaults, validate } = record;
  const [saveError, setSaveError] = useState("");
  const subscribe = useCallback((notify: () => void) => {
    function onStorage(event: StorageEvent) {
      if (event.key === key || event.key === null) notify();
    }
    function onWrite(event: Event) {
      if (event instanceof CustomEvent && event.detail === key) notify();
    }
    window.addEventListener("storage", onStorage);
    window.addEventListener(localRecordChanged, onWrite);
    window.addEventListener("pageshow", notify);
    return () => {
      window.removeEventListener("storage", onStorage);
      window.removeEventListener(localRecordChanged, onWrite);
      window.removeEventListener("pageshow", notify);
    };
  }, [key]);

  const read = useCallback(() => readLocalValue(key), [key]);
  const raw = useSyncExternalStore(subscribe, read, serverValue);
  const snapshot = useMemo(() => decodeLocalRecord({ key, defaults, validate }, raw), [key, defaults, validate, raw]);

  function save(update: (current: T) => T) {
    try {
      const current = read();
      if (current === undefined) throw new Error("Local storage is unavailable.");
      const latest = decodeLocalRecord(record, current);
      if (!latest.writable) {
        setSaveError(latest.issue);
        return false;
      }
      writeLocalRecord(record, update(latest.value));
      setSaveError("");
      return true;
    } catch {
      setSaveError("Couldn’t save changes in this browser. Try again.");
      return false;
    }
  }

  return { value: snapshot.value, issue: saveError || snapshot.issue, save };
}
