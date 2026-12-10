import { isValidEmail } from "@/features/auth/validation";
import { isRecord } from "@/features/preferences/localRecord";

export type Contact = { id: string; name: string; email: string; company: string; phone: string; notes: string };
export type ContactFields = Omit<Contact, "id">;
export const blankContact: ContactFields = { name: "", email: "", company: "", phone: "", notes: "" };
export const contactLimits = { name: 80, email: 254, company: 120, phone: 40, notes: 1000 };

export function validateContactFields(fields: ContactFields) {
  return {
    name: !fields.name.trim() ? "Enter a full name." : "",
    email: !isValidEmail(fields.email.trim()) ? "Enter a valid email address." : "",
  };
}

function isContact(value: unknown): value is Contact {
  if (!isRecord(value) || typeof value.id !== "string" || !value.id || value.id.length > 100) return false;
  return (Object.keys(contactLimits) as (keyof ContactFields)[]).every((key) => (
    typeof value[key] === "string" && value[key].length <= contactLimits[key]
  )) && typeof value.name === "string" && Boolean(value.name.trim()) && typeof value.email === "string" && isValidEmail(value.email);
}

function validateContacts(value: unknown): Contact[] | null {
  if (!Array.isArray(value)) return null;
  const ids = new Set<string>();
  const emails = new Set<string>();
  return value.filter(isContact).filter((contact) => {
    const email = contact.email.toLowerCase();
    if (ids.has(contact.id) || emails.has(email)) return false;
    ids.add(contact.id);
    emails.add(email);
    return true;
  });
}

const emptyContacts: Contact[] = [];

export function contactsRecord(email: string) {
  return { key: "brandzyla.contacts." + email.toLowerCase(), defaults: emptyContacts, validate: validateContacts };
}
