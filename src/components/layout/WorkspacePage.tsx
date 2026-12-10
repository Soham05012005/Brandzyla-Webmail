"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { Icon } from "@/components/ui/Icon";
import { AccountMenu } from "@/features/auth/components/AccountMenu";
import { SessionLoading } from "@/features/auth/components/SessionLoading";
import { demoAuthService } from "@/features/auth/demo-service";
import { useDemoRoute } from "@/features/auth/useDemoRoute";
import { preferencesRecord, profileInitials } from "@/features/preferences/model";
import { useLocalRecord } from "@/features/preferences/useLocalRecord";
import { ConnectivityNotice } from "@/features/pwa/PwaRuntime";
import { workspacePages, type WorkspaceRoute } from "./workspace-routes";

type PreferenceState = ReturnType<typeof useLocalRecord<ReturnType<typeof preferencesRecord>["defaults"]>>;
type WorkspaceContent = (email: string, preferences: PreferenceState) => ReactNode;

export function WorkspacePage({ route, children }: { route: WorkspaceRoute; children: WorkspaceContent }) {
  const { email, ready } = useDemoRoute(route);
  if (!ready || !email) return <SessionLoading />;
  return <WorkspaceFrame key={email} email={email} route={route}>{children}</WorkspaceFrame>;
}

function WorkspaceFrame({ email, route, children }: { email: string; route: WorkspaceRoute; children: WorkspaceContent }) {
  const preferences = useLocalRecord(preferencesRecord(email));
  const profile = preferences.value;
  const page = workspacePages[route];
  return (
    <div className="workspace-page">
      <header className="workspace-top">
        <Link className="workspace-brand" href="/mail" aria-label="Brandzyla Mail inbox">
          <span className="brand-mark"><Icon name="logo" size={22} /></span>
          <span className="brand-name">Brandzyla <span>Mail</span></span>
        </Link>
        <AccountMenu email={email} activeRoute={route} onLogout={demoAuthService.signOut}
          name={profile.displayName} initials={profileInitials(email, profile)} />
      </header>
      <div className="workspace-shell">
        <nav className="workspace-navigation" aria-label="Workspace">
          <Link href="/mail"><Icon name="back" size={17} /> Mailbox</Link>
          {Object.entries(workspacePages).map(([href, item]) => (
            <Link key={href} href={href} aria-current={href === route ? "page" : undefined}>{item.label}</Link>
          ))}
        </nav>
        <main className="workspace-main">
          <header className="workspace-heading"><h1>{page.label}</h1><p>{page.description}</p></header>
          <ConnectivityNotice />
          {children(email, preferences)}
        </main>
      </div>
    </div>
  );
}
