"use client";

import { useState } from "react";
import Link from "next/link";
import { WorkspacePage } from "@/components/layout/WorkspacePage";
import { FormFeedback, WorkspaceCard } from "@/components/ui/WorkspaceForm";
import { useLocalRecord } from "@/features/preferences/useLocalRecord";
import { AppControls } from "@/features/pwa/AppControls";

const questions = [
  ["How do I organize my inbox?", "Use the sidebar to switch folders. Open a message and choose Label to assign a label. Archive keeps messages out of the inbox, and Restore returns them to their previous folder."],
  ["How do I save or reopen a draft?", "The composer saves changes automatically. Wait for Draft saved, then return through the Drafts folder. Minimize keeps the composer open while you browse."],
  ["What does Draft partially saved mean?", "The draft details were saved but some attachment files are still temporary or unavailable. Retry attachment storage before refreshing. Reattach any file marked unavailable."],
  ["How do I recover when browser storage fails?", "Keep the composer open, allow browser storage or free up browser space, then use the retry button. Copy important text before signing out or closing the tab."],
  ["Does Send deliver an email?", "Send adds your message to the local demo Sent folder. Scheduled items also stay in this browser and are never delivered."],
  ["How does the demo account work?", "Use a valid email and a placeholder password to sign in. The email selects the local mailbox. The account menu opens your profile, preferences, and logout."],
  ["Can I use the same mailbox in another browser?", "Mailbox data, preferences, and attachments are stored in this browser. Clearing site data removes the saved local data."],
] as const;

const validateFeedback = (data: unknown) => typeof data === "string" && data.length <= 2000 ? data : null;

export function HelpScreen() {
  return <WorkspacePage route="/help">{(email) => <Help email={email} />}</WorkspacePage>;
}

function Help({ email }: { email: string }) {
  const [query, setQuery] = useState("");
  const feedback = useLocalRecord({ key: "brandzyla.feedback." + email.toLowerCase(), defaults: "", validate: validateFeedback });
  const [note, setNote] = useState(feedback.value);
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const matches = questions.filter((question) => question.join(" ").toLowerCase().includes(query.trim().toLowerCase()));

  return <div className="workspace-stack">
    <div className="help-quick">
      <WorkspaceCard title="Getting started"><p>Open a folder, select a message, or choose Compose. Use the plus button beside Labels to create a label.</p>
        <Link className="workspace-link" href="/mail">Open mailbox</Link></WorkspaceCard>
      <WorkspaceCard title="Account help"><p>Find your demo identity in My Profile, and choose a theme or inbox layout in Settings.</p>
        <div className="workspace-actions"><Link className="workspace-link" href="/profile">My Profile</Link>
          <Link className="workspace-link" href="/settings">Settings</Link></div></WorkspaceCard>
    </div>
    <WorkspaceCard title="Frequently asked questions" description="Find help with drafts, attachments, folders, and demo storage.">
      <input type="search" aria-label="Search frequently asked questions" className="workspace-input" placeholder="Search answers"
        value={query} onChange={(event) => setQuery(event.target.value)} />
      <div className="faq-list">
        {matches.map(([question, answer]) => <details key={question}><summary>{question}</summary><p>{answer}</p></details>)}
        {matches.length === 0 && <p className="workspace-muted" role="status">No answers match your search.</p>}
      </div>
    </WorkspaceCard>
    <WorkspaceCard title="Keyboard shortcuts">
      <dl className="shortcut-list">
        <div><dt><kbd>Tab</kbd> / <kbd>Shift</kbd> + <kbd>Tab</kbd></dt><dd>Move between controls. The mobile composer keeps focus inside while open.</dd></div>
        <div><dt><kbd>Esc</kbd></dt><dd>Close the composer, account menu, or mobile mailbox menu when it has focus.</dd></div>
        <div><dt><kbd>←</kbd> / <kbd>→</kbd></dt><dd>Resize a focused desktop panel divider.</dd></div>
        <div><dt><kbd>Home</kbd> / <kbd>End</kbd></dt><dd>Move a focused divider to its minimum or maximum width.</dd></div>
        <div><dt><kbd>↑</kbd> / <kbd>↓</kbd>, <kbd>Enter</kbd></dt><dd>Choose a contact while recipient suggestions are open.</dd></div>
      </dl>
    </WorkspaceCard>
    <AppControls unsaved={note.trim() !== feedback.value.trim()} />
    <WorkspaceCard title="Support and feedback" description="Save a feedback note in this browser. No support server receives it.">
      <form className="workspace-form" onSubmit={(event) => {
        event.preventDefault();
        if (!note.trim()) {
          setError("Enter a feedback note.");
          return;
        }
        setError("");
        setStatus(feedback.save(() => note.trim()) ? "Feedback saved in this browser." : "");
      }}>
        <label>Feedback <textarea value={note} rows={4} maxLength={2000} onChange={(event) => {
          setNote(event.target.value);
          setStatus("");
          setError("");
        }} /></label>
        <button type="submit" className="primary-button">Save demo feedback</button>
        <FormFeedback issue={error || feedback.issue} success={status} />
      </form>
    </WorkspaceCard>
  </div>;
}
