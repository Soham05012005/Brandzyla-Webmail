import type { Metadata } from "next";
import { HelpScreen } from "@/features/help/HelpScreen";

export const metadata: Metadata = { title: "Help & Support | Brandzyla Mail" };

export default function HelpPage() {
  return <HelpScreen />;
}
