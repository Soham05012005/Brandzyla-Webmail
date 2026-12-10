import type { Metadata } from "next";
import { ProfileScreen } from "@/features/profile/ProfileScreen";

export const metadata: Metadata = { title: "My Profile | Brandzyla Mail" };

export default function ProfilePage() {
  return <ProfileScreen />;
}
