"use client";

import { useState } from "react";
import { WorkspaceCard } from "@/components/ui/WorkspaceForm";
import { applyWaitingUpdate, useOnline, usePwa } from "./PwaRuntime";

export function AppControls({ unsaved }: { unsaved: boolean }) {
  const { install, installNotice, installed, homeScreen, update } = usePwa();
  const online = useOnline();
  const [applying, setApplying] = useState(false);
  const [notice, setNotice] = useState("");

  async function updateApp() {
    if (unsaved || applying) return;
    setApplying(true);
    setNotice("");
    const result = await applyWaitingUpdate();
    setNotice(result === "blocked" ? "Finish editing and close other Brandzyla Mail tabs or windows, then try again."
      : result === "failed" ? "The update could not be applied. Try again when connected." : "");
    setApplying(false);
  }

  return (
    <div id="app-install">
      <WorkspaceCard title="Installation and updates">
        {installed ? <p>Brandzyla Mail is installed.</p> : install ? (
          <div className="workspace-actions"><button type="button" className="secondary-button" disabled={!online}
            onClick={() => void install()}>Install Brandzyla Mail</button></div>
        ) : <p>{homeScreen
          ? "In Safari on iPhone or iPad, choose Share → Add to Home Screen."
          : "In Safari on macOS Sonoma or later, choose File → Add to Dock. In other browsers, use the install option in the address bar or menu if available."}</p>}
        <p role="status" hidden={!installNotice}>{installNotice}</p>
        <p role="status" hidden={update === "none"}>
          {update === "available" ? "A new version of Brandzyla Mail is available."
            : update === "activating" ? "Applying the update…"
            : update === "ready" ? "The update is ready. Reload when you’re ready to use it." : ""}
        </p>
        {(update === "available" || update === "ready") && <div className="workspace-actions">
          {update === "available" ? (
            <button type="button" className="secondary-button" disabled={!online || unsaved || applying}
              onClick={() => void updateApp()}>{applying ? "Applying…" : "Update app"}</button>
          ) : (
            <button type="button" className="secondary-button" disabled={!online || unsaved}
              onClick={() => { if (navigator.onLine && !unsaved) window.location.reload(); }}>Reload app</button>
          )}
          {unsaved && <p className="workspace-muted">Save your feedback before updating or reloading.</p>}
        </div>}
        <p role="status" hidden={!notice || update !== "available"}>{notice}</p>
      </WorkspaceCard>
    </div>
  );
}
