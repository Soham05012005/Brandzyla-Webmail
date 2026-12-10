import { useEffect, useRef, useState } from "react";
import type { Mailbox } from "./storage/mailbox-schema";
import { loadMailbox, mailboxStorageKey, persistMailbox } from "./storage/mailbox-storage";
import { deleteAttachment } from "./storage/attachment-storage";

function attachmentIds(mailbox: Mailbox) {
  return new Set(mailbox.messages.flatMap((message) => message.files?.map(({ id }) => id) ?? []));
}

export function useMailbox(email: string) {
  const key = mailboxStorageKey(email);
  const [snapshot, setSnapshot] = useState(() => ({ ...loadMailbox(key), dirty: false }));
  const live = useRef(snapshot);
  const pendingFileCleanup = useRef(new Set<string>());

  useEffect(() => {
    function sync(event: StorageEvent) {
      if (event.key !== key && event.key !== null) return;
      if (live.current.dirty) {
        const next = { ...live.current, notice: "Another tab changed the saved mailbox. This tab’s unsaved changes are still open. Refresh to load the saved mailbox." };
        live.current = next;
        setSnapshot(next);
        return;
      }
      const next = { ...loadMailbox(key), dirty: false };
      live.current = next;
      setSnapshot(next);
    }
    window.addEventListener("storage", sync);
    return () => window.removeEventListener("storage", sync);
  }, [key]);

  function change(update: (mailbox: Mailbox) => Mailbox, { requirePersistence = false, onFailure }: {
    requirePersistence?: boolean;
    onFailure?: (notice: string) => void;
  } = {}): boolean {
    const previous = live.current;
    const mailbox = update(previous.mailbox);
    if (mailbox === previous.mailbox && !previous.dirty) return previous.writable && previous.raw !== undefined;

    let next = { ...previous, mailbox, dirty: true };
    try {
      const saved = persistMailbox(key, mailbox, previous);
      if (saved) next = { ...saved, dirty: false };
    } catch (error) {
      const conflict = error instanceof Error && error.message.startsWith("The saved mailbox changed");
      next.notice = conflict ? error.message : "Could not save mailbox changes. They are still open in this tab. Try saving again.";
    }
    if (requirePersistence && next.dirty) {
      onFailure?.(next.notice);
      return false;
    }

    live.current = next;
    setSnapshot(next);
    const retained = attachmentIds(mailbox);
    for (const id of attachmentIds(previous.mailbox)) {
      if (!retained.has(id)) pendingFileCleanup.current.add(id);
    }
    if (!next.dirty) {
      for (const id of pendingFileCleanup.current) {
        pendingFileCleanup.current.delete(id);
        if (!retained.has(id)) {
          void deleteAttachment(id).then((removed) => {
            if (!removed) pendingFileCleanup.current.add(id);
          });
        }
      }
    }
    return !next.dirty;
  }

  return { ...snapshot, live, change };
}
