import type { Metadata } from "next";
import { SignupScreen } from "@/features/auth/components/SignupScreen";

export const metadata: Metadata = { title: "Create an account | Brandzyla Mail" };

export default function SignupPage() {
  return <SignupScreen />;
}
