import type { Metadata } from "next";
import { LoginScreen } from "@/features/auth/components/LoginForm";

export const metadata: Metadata = { title: "Sign in | Brandzyla Mail" };

export default function LoginPage() {
  return <LoginScreen />;
}
