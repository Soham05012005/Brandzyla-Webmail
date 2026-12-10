"use client";

import { MailLayout } from "@/components/layout/MailLayout";
import { SessionLoading } from "@/features/auth/components/SessionLoading";
import { demoAuthService } from "@/features/auth/demo-service";
import { useDemoRoute } from "@/features/auth/useDemoRoute";

export function MailScreen() {
  const { email, ready } = useDemoRoute("/mail");
  if (!ready || !email) return <SessionLoading />;

  return <MailLayout key={email} email={email} onLogout={demoAuthService.signOut} />;
}
