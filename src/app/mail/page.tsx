import type { Metadata } from "next";
import { MailScreen } from "./MailScreen";

export const metadata: Metadata = { title: "Mailbox | Brandzyla Mail" };

export default function MailPage() {
  return <MailScreen />;
}
