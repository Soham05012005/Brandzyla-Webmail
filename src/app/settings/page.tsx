import type { Metadata } from "next";
import { SettingsScreen } from "@/features/preferences/SettingsScreen";

export const metadata: Metadata = { title: "Settings | Brandzyla Mail" };

export default function SettingsPage() {
  return <SettingsScreen />;
}
