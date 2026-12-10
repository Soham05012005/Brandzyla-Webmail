import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Icon } from "@/components/ui/Icon";
import { accountRoutes, workspacePages, type WorkspaceRoute } from "@/components/layout/workspace-routes";
import { usePwa } from "@/features/pwa/PwaRuntime";

export function AccountMenu({ email, onLogout, onNavigate, name, initials, activeRoute }: {
  email: string;
  onLogout: () => Promise<void>;
  onNavigate?: () => boolean;
  name?: string;
  initials?: string;
  activeRoute?: WorkspaceRoute;
}) {
  const [open, setOpen] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const [error, setError] = useState("");
  const { update } = usePwa();
  const account = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    function closeOnOutsidePress(event: PointerEvent) {
      if (event.target instanceof Node && !account.current?.contains(event.target)) setOpen(false);
    }
    document.addEventListener("pointerdown", closeOnOutsidePress);
    return () => document.removeEventListener("pointerdown", closeOnOutsidePress);
  }, [open]);

  async function logout() {
    setSigningOut(true);
    setError("");
    try {
      await onLogout();
    } catch {
      setError("Couldn’t clear the demo session. Try signing out again.");
    } finally {
      setSigningOut(false);
    }
  }

  return (
    <div className="account" ref={account} onKeyDown={(event) => {
      if (event.key === "Escape" && open) {
        event.stopPropagation();
        setOpen(false);
        trigger.current?.focus();
      }
    }} onBlur={(event) => {
      if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false);
    }}>
      <button ref={trigger} type="button" className="account-trigger" aria-label="Demo account"
        aria-expanded={open} aria-controls="demo-account-panel" onClick={() => setOpen(!open)}>
        <span className="account-avatar" aria-hidden="true">{initials || <Icon name="user" size={18} />}</span>
        <span className="account-text">
          <strong className="truncate">{name || "Demo account"}</strong>
          <span className="truncate">{email}</span>
        </span>
      </button>
      <div id="demo-account-panel" className="account-panel" hidden={!open}>
        <p className="account-panel-label">Demo account</p>
        <p className="account-panel-email">{email}</p>
        <button type="button" className="account-logout" onClick={logout} disabled={signingOut}>
          <Icon name="logout" size={17} /> {signingOut ? "Signing out…" : "Log out"}
        </button>
        <nav className="account-links" aria-label="Account pages">
          {accountRoutes.map((route) => {
            const showUpdate = route === "/help" && update !== "none";
            return <Link key={route} href={showUpdate ? "/help#app-install" : route} aria-current={activeRoute === route ? "page" : undefined}
              onNavigate={(event) => {
                if (onNavigate && !onNavigate()) event.preventDefault();
                else setOpen(false);
              }}>{showUpdate ? "Help · Update available" : workspacePages[route].label}</Link>;
          })}
        </nav>
        {error && <p className="login-error" role="alert">{error}</p>}
      </div>
    </div>
  );
}
