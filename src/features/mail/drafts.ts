import { isValidEmail } from "@/features/auth/validation";
import type { ComposeContent, ComposeSeed, Message } from "./types";

export function newMailId(prefix: string): string {
  return `${prefix}-${Array.from(crypto.getRandomValues(new Uint32Array(4)), (part) => part.toString(16)).join("-")}`;
}

export function recipients(value: string, seen = new Set<string>()): string[] {
  if (!value.trim()) return [];
  return value.split(",").map((address) => address.trim()).filter((address) => {
    const key = address.toLowerCase();
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

export function validRecipients(value: string): boolean {
  return recipients(value).every(isValidEmail);
}

export function normalizeRecipientFields({ to, cc, bcc }: Pick<ComposeContent, "to" | "cc" | "bcc">) {
  const seen = new Set<string>();
  // Keep incomplete input in drafts. A valid address belongs to its first field in To, CC, BCC order.
  const normalize = (value: string) => validRecipients(value) ? recipients(value, seen).join(",") : value;
  return { to: normalize(to), cc: normalize(cc), bcc: normalize(bcc) };
}

export function meaningful(content: ComposeContent): boolean {
  return Boolean([content.to, content.cc, content.bcc, content.subject, content.body].some((field) => field.trim()) || content.files.length);
}

export function draftSeed(message: Message): ComposeSeed {
  return {
    to: message.draft?.to ?? message.recipients?.join(", "),
    cc: message.draft?.cc ?? message.ccRecipients?.join(", "),
    bcc: message.draft?.bcc ?? message.bccRecipients?.join(", "),
    subject: message.subject,
    body: message.body.join(message.draft ? "\n" : "\n\n"),
    html: message.html,
    files: message.files,
  };
}

export function composedMessage(id: string, email: string, content: ComposeContent, previous?: Message): Message {
  const now = new Date();
  return {
    id,
    sender: email,
    address: email,
    initials: email.slice(0, 2).toUpperCase(),
    avatar: "violet",
    subject: content.subject,
    preview: content.body.replace(/\s+/g, " ").trim(),
    body: content.body ? content.body.split("\n") : [],
    html: content.html,
    time: new Intl.DateTimeFormat("en", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }).format(now),
    dateTime: now.toISOString().slice(0, -1),
    folder: "Drafts",
    labels: previous?.labels ?? [],
    starred: previous?.starred,
    files: content.files,
    draft: { to: content.to, cc: content.cc, bcc: content.bcc, createdAt: previous?.draft?.createdAt ?? previous?.dateTime ?? now.toISOString().slice(0, -1) },
  };
}

const allowedTags = new Set(["b", "strong", "i", "em", "u", "ul", "ol", "li", "p", "div", "br", "blockquote", "s", "strike"]);
const ignoredTags = new Set(["script", "style", "noscript", "iframe", "object", "template"]);

export function sanitizeMailHtml(html: string): string {
  const input = document.createElement("template");
  input.innerHTML = html;
  const output = document.createElement("div");

  function copy(from: Node, to: Node) {
    for (const child of from.childNodes) {
      if (child.nodeType === Node.TEXT_NODE) {
        to.appendChild(document.createTextNode(child.textContent ?? ""));
      } else if (child instanceof Element && !ignoredTags.has(child.localName)) {
        if (allowedTags.has(child.localName)) {
          const element = document.createElement(child.localName);
          copy(child, element);
          to.appendChild(element);
        } else {
          copy(child, to);
        }
      }
    }
  }

  copy(input.content, output);
  return output.innerHTML;
}
