import type { Metadata } from "next";
import { ContactsScreen } from "@/features/contacts/ContactsScreen";

export const metadata: Metadata = { title: "Contacts | Brandzyla Mail" };

export default function ContactsPage() {
  return <ContactsScreen />;
}
