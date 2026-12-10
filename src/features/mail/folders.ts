import type { Mailbox } from "./storage/mailbox-schema";
import { mailCollections, mailFolders, type Message } from "./types";

export const maxFolderNameLength = 50;

export function folderNameKey(name: string) {
  return name.trim().normalize("NFC").toLowerCase();
}

export const reservedFolderNames = new Set([...mailFolders, ...mailCollections].map(folderNameKey));

export function canFileMessage(message: Message) {
  return !message.archived && (message.folder === "Inbox" || message.folder === "Sent");
}

export type FolderOperation =
  | { kind: "create" | "rename"; id: string; name: string }
  | { kind: "delete"; id: string }
  | { kind: "move"; messageId: string; folderId: string | null };

export function applyFolderOperation(mailbox: Mailbox, operation: FolderOperation): Mailbox | string {
  const { folders, messages } = mailbox;
  if (operation.kind === "move") {
    const { messageId, folderId } = operation;
    const message = messages.find(({ id }) => id === messageId);
    if (!message || !canFileMessage(message)) return "This email is no longer available to move.";
    if (folderId && !folders.some(({ id }) => id === folderId)) return "That folder is no longer available.";
    return {
      ...mailbox,
      messages: messages.map((entry) => entry === message ? { ...entry, customFolderId: folderId ?? undefined } : entry),
    };
  }

  const folder = folders.find(({ id }) => id === operation.id);
  if (operation.kind !== "create" && !folder) return "That folder is no longer available.";
  if (operation.kind === "delete") {
    return {
      ...mailbox,
      folders: folders.filter(({ id }) => id !== operation.id),
      messages: messages.map((entry) => entry.customFolderId === operation.id ? { ...entry, customFolderId: undefined } : entry),
    };
  }

  const name = operation.name.trim();
  const key = folderNameKey(name);
  if (!key) return "Enter a folder name.";
  if (name.length > maxFolderNameLength) return `Use ${maxFolderNameLength} characters or fewer.`;
  if (reservedFolderNames.has(key) || folders.some((entry) => entry !== folder && folderNameKey(entry.name) === key)) {
    return "A folder with that name already exists.";
  }
  if (operation.kind === "create" && folder) return "Couldn’t create that folder. Try again.";
  const next = { id: operation.id, name };
  return { ...mailbox, folders: folder ? folders.map((entry) => entry === folder ? next : entry) : [...folders, next] };
}
