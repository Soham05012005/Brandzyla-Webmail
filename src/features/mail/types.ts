export const mailFolders = [
  "Inbox",
  "Sent",
  "Drafts",
  "Starred",
  "Spam",
  "Trash",
  "Scheduled",
  "Archive",
] as const;

export type MailFolder = (typeof mailFolders)[number];
export type MessageFolder = Exclude<MailFolder, "Starred" | "Archive">;
export const mailCollections = ["Personal", "Work", "Projects"] as const;
export type CustomFolder = { id: string; name: string };
export type FileReference = { id: string; name: string; type: string; size: number };
export type MailView =
  | { kind: "folder"; name: MailFolder }
  | { kind: "collection"; name: string }
  | { kind: "custom"; id: string }
  | { kind: "label"; id: string };

export type MailLabel = {
  id: string;
  name: string;
  color: "navy" | "blue" | "violet" | "green" | "orange";
};

export type Message = {
  id: string;
  sender: string;
  address: string;
  recipients?: string[];
  ccRecipients?: string[];
  bccRecipients?: string[];
  initials: string;
  avatar: "green" | "blue" | "violet" | "orange" | "navy";
  subject: string;
  preview: string;
  body: string[];
  signature?: string;
  time: string;
  dateTime: string;
  folder: MessageFolder;
  archived?: boolean;
  restoreHistory?: { folder: MessageFolder; archived: boolean }[];
  collection?: string;
  customFolderId?: string;
  labels: string[];
  unread?: boolean;
  starred?: boolean;
  attachment?: string;
  files?: FileReference[];
  html?: string;
  draft?: { to: string; cc: string; bcc: string; createdAt: string };
  demoSent?: boolean;
  artwork?: "recipe";
};

export type MessageAction = "Reply" | "Forward" | "Spam" | "Label" | "Delete" | "Archive" | "Restore" | "Unread";

export type ComposeContent = {
  to: string;
  cc: string;
  bcc: string;
  subject: string;
  body: string;
  html: string;
  files: FileReference[];
};

export type ComposeSeed = Partial<ComposeContent>;
