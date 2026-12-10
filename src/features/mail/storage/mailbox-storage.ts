import { demoLabels, demoMessages } from "../mock-data";
import { mailboxVersion, parseMailbox, type Mailbox } from "./mailbox-schema";

export const initialMailbox: Mailbox = { version: mailboxVersion, messages: demoMessages, labels: demoLabels, folders: [] };

export type MailboxSnapshot = {
  mailbox: Mailbox;
  raw: string | null | undefined;
  writable: boolean;
  notice: string;
};

export function mailboxStorageKey(email: string): string {
  return `brandzyla.mailbox.${email.toLowerCase()}`;
}

export function loadMailbox(key: string): MailboxSnapshot {
  let raw: string | null;
  try {
    raw = window.localStorage.getItem(key);
  } catch {
    return { mailbox: initialMailbox, raw: undefined, writable: true, notice: "Mailbox storage is unavailable. Changes may only last in this tab." };
  }
  if (raw === null) return { mailbox: initialMailbox, raw, writable: true, notice: "" };

  try {
    const stored: unknown = JSON.parse(raw);
    const result = parseMailbox(stored);
    if (result) {
      return {
        mailbox: result.mailbox, raw, writable: true,
        notice: result.repaired ? "Some saved mailbox entries or references were invalid. Valid entries were recovered." : "",
      };
    }
  } catch {
    // Preserve unreadable data for recovery.
  }
  return {
    mailbox: initialMailbox, raw, writable: false,
    notice: "Saved mailbox data could not be read or uses an unsupported version. The original data is preserved. Changes in this view are temporary.",
  };
}

export function persistMailbox(key: string, mailbox: Mailbox, expected: MailboxSnapshot): MailboxSnapshot | null {
  if (!expected.writable) return null;
  const current = window.localStorage.getItem(key);
  if (current !== (expected.raw ?? null)) {
    throw new Error("The saved mailbox changed in another tab. This tab’s changes are unsaved. Refresh to load the saved mailbox.");
  }
  const raw = JSON.stringify(mailbox);
  if (raw !== current) window.localStorage.setItem(key, raw);
  return { mailbox, raw, writable: true, notice: "" };
}
