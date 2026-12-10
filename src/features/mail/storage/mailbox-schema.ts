import { folderNameKey, maxFolderNameLength, reservedFolderNames } from "../folders";
import { mailFolders, type CustomFolder, type FileReference, type MailLabel, type Message } from "../types";

export const mailboxVersion = 2;

export type Mailbox = {
  version: typeof mailboxVersion;
  messages: Message[];
  labels: MailLabel[];
  folders: CustomFolder[];
};

type RecordValue = Record<string, unknown>;
const folders: readonly string[] = mailFolders.filter((name) => name !== "Archive" && name !== "Starred");
const colors: readonly string[] = ["navy", "blue", "violet", "green", "orange"];

function record(value: unknown): value is RecordValue {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function strings(value: unknown): value is string[] {
  return Array.isArray(value) && value.every((item) => typeof item === "string");
}

function folder(value: unknown) {
  return typeof value === "string" && folders.includes(value);
}

function date(value: unknown) {
  return typeof value === "string" && Number.isFinite(Date.parse(value + "Z"));
}

function label(value: unknown): value is MailLabel {
  return record(value) && typeof value.id === "string" && Boolean(value.id) &&
    typeof value.name === "string" && Boolean(value.name.trim()) &&
    typeof value.color === "string" && colors.includes(value.color);
}

function file(value: unknown): value is FileReference {
  return record(value) && typeof value.id === "string" && Boolean(value.id) &&
    typeof value.name === "string" && typeof value.type === "string" &&
    typeof value.size === "number" && Number.isSafeInteger(value.size) && value.size >= 0;
}

function message(value: unknown): value is Message {
  if (!record(value)) return false;
  const required = ["id", "sender", "address", "initials", "subject", "preview", "time"];
  const optionalText = ["signature", "collection", "attachment", "html"];
  const optionalBoolean = ["archived", "unread", "starred", "demoSent"];
  const optionalLists = ["recipients", "ccRecipients", "bccRecipients"];
  return required.every((key) => typeof value[key] === "string") && Boolean(value.id) &&
    typeof value.avatar === "string" && ["green", "blue", "violet", "orange", "navy"].includes(value.avatar) &&
    optionalText.every((key) => value[key] === undefined || typeof value[key] === "string") &&
    optionalBoolean.every((key) => value[key] === undefined || typeof value[key] === "boolean") &&
    optionalLists.every((key) => value[key] === undefined || strings(value[key])) &&
    (value.artwork === undefined || value.artwork === "recipe") &&
    folder(value.folder) && date(value.dateTime) && strings(value.body) && strings(value.labels) &&
    (value.files === undefined || (Array.isArray(value.files) && value.files.every(file))) &&
    (value.restoreHistory === undefined || (Array.isArray(value.restoreHistory) && value.restoreHistory.every(
      (entry) => record(entry) && folder(entry.folder) && typeof entry.archived === "boolean",
    ))) &&
    (value.draft === undefined || (record(value.draft) && date(value.draft.createdAt) &&
      typeof value.draft.to === "string" && typeof value.draft.cc === "string" && typeof value.draft.bcc === "string"));
}

function unique<T extends { id: string }>(items: T[]): T[] {
  const ids = new Set<string>();
  return items.filter(({ id }) => {
    if (ids.has(id)) return false;
    ids.add(id);
    return true;
  });
}

export function parseMailbox(value: unknown): { mailbox: Mailbox; repaired: boolean } | null {
  if (!record(value) || (value.version !== 1 && value.version !== mailboxVersion) ||
    !Array.isArray(value.messages) || !Array.isArray(value.labels)) return null;

  const labels = unique(value.labels.filter(label));
  const labelIds = new Set(labels.map(({ id }) => id));
  const valid = unique(value.messages.filter(message));
  let repaired = labels.length !== value.labels.length || valid.length !== value.messages.length;
  const customFolders: CustomFolder[] = [];
  const customIds = new Set<string>();
  const names = new Set(reservedFolderNames);
  if (value.version === mailboxVersion) {
    if (!Array.isArray(value.folders)) repaired = true;
    else for (const entry of value.folders) {
      if (!record(entry) || typeof entry.id !== "string" || !entry.id.trim() || customIds.has(entry.id) ||
        typeof entry.name !== "string" || !entry.name.trim() || entry.name.trim().length > maxFolderNameLength ||
        names.has(folderNameKey(entry.name))) {
        repaired = true;
        continue;
      }
      customFolders.push({ id: entry.id, name: entry.name.trim() });
      customIds.add(entry.id);
      names.add(folderNameKey(entry.name));
    }
  }
  const messages = valid.map((entry) => {
    const assignments = [...new Set(entry.labels.filter((id) => labelIds.has(id)))];
    const files = entry.files && unique(entry.files);
    const customFolderId = typeof entry.customFolderId === "string" && customIds.has(entry.customFolderId)
      ? entry.customFolderId : undefined;
    if (assignments.length === entry.labels.length && files?.length === entry.files?.length &&
      customFolderId === entry.customFolderId) return entry;
    repaired = true;
    return { ...entry, labels: assignments, files, customFolderId };
  });
  return { mailbox: { version: mailboxVersion, messages, labels, folders: customFolders }, repaired };
}
