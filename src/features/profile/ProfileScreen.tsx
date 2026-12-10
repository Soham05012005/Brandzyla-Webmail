"use client";

import { useState } from "react";
import { WorkspacePage } from "@/components/layout/WorkspacePage";
import { FormFeedback, WorkspaceCard } from "@/components/ui/WorkspaceForm";
import { preferencesRecord, profileInitials } from "@/features/preferences/model";
import { SignatureForm } from "@/features/preferences/SignatureForm";
import type { useLocalRecord } from "@/features/preferences/useLocalRecord";

export function ProfileScreen() {
  return <WorkspacePage route="/profile">{(email, preferences) => <Profile email={email} preferences={preferences} />}</WorkspacePage>;
}

type Preferences = ReturnType<typeof preferencesRecord>["defaults"];

function Profile({ email, preferences }: { email: string; preferences: ReturnType<typeof useLocalRecord<Preferences>> }) {
  const { value, issue, save } = preferences;
  const [name, setName] = useState(value.displayName);
  const [initials, setInitials] = useState(value.initials);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState("");

  return <div className="workspace-stack">
    <WorkspaceCard title="Account details">
      <div className="profile-card">
        <span className="profile-avatar" aria-hidden="true">{profileInitials(email, value)}</span>
        <div><strong>{value.displayName || "Demo account"}</strong><p>{email}</p><span className="demo-chip">Demo account</span></div>
      </div>
      <p className="workspace-muted">Your sign-in email identifies this demo mailbox. Profile edits are saved in this browser.</p>
    </WorkspaceCard>
    <WorkspaceCard title="Profile preferences" description="Choose a display name and initials for your workspace.">
      <form className="workspace-form" noValidate onSubmit={(event) => {
        event.preventDefault();
        if (!name.trim()) {
          setError("Enter a display name.");
          event.currentTarget.querySelector("input")?.focus();
          return;
        }
        setError("");
        const committed = save((current) => ({ ...current, displayName: name.trim(), initials: initials.trim().toUpperCase() }));
        setSaved(committed ? "Profile saved in this browser." : "");
      }}>
        <label>Display name <input value={name} maxLength={80} required aria-invalid={Boolean(error)} aria-describedby={error ? "profile-error" : undefined}
          onChange={(event) => { setName(event.target.value); setError(""); setSaved(""); }} /></label>
        {error && <p id="profile-error" role="alert" className="form-error">{error}</p>}
        <label>Avatar initials <input value={initials} maxLength={3} placeholder={profileInitials(email, { displayName: name, initials: "" })}
          onChange={(event) => { setInitials(event.target.value); setSaved(""); }} /></label>
        <button className="primary-button" type="submit">Save profile</button>
        <FormFeedback issue={issue} success={saved} />
      </form>
    </WorkspaceCard>
    <SignatureForm value={value} save={(signature) => save((current) => ({ ...current, ...signature }))} />
  </div>;
}
