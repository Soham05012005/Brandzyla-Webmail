import type { ReactNode } from "react";
import { Icon } from "@/components/ui/Icon";
import { ConnectivityNotice } from "@/features/pwa/PwaRuntime";

export function AuthFrame({ title, demoText, children }: { title: string; demoText: string; children: ReactNode }) {
  return (
    <main className="login-screen">
      <div className="login-card">
        <div className="login-art" aria-hidden="true">
          <div className="login-art-inbox">
            <div className="login-art-bar"><i /><i /><i /></div>
            <div className="login-art-panes">
              <div className="login-art-nav"><Icon name="logo" size={24} /><i /><i /><i /><i /></div>
              <div className="login-art-list"><i /><i /><i /><i /></div>
              <div className="login-art-reader"><Icon name="inbox" size={36} /><i /><i /></div>
            </div>
          </div>
          <span className="login-art-mark"><Icon name="send" size={29} /></span>
        </div>
        <section className="login-panel" aria-labelledby="login-heading">
          <div className="login-brand">
            <span className="brand-mark"><Icon name="logo" size={23} /></span>
            <span className="brand-name">Brandzyla <span>Mail</span></span>
          </div>
          <h1 id="login-heading">{title}</h1>
          <div className="login-demo"><strong>Demo workspace</strong><p>{demoText}</p></div>
          <ConnectivityNotice />
          {children}
        </section>
      </div>
    </main>
  );
}
