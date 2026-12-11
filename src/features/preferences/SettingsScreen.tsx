"use client";

import { useEffect, useState } from "react";
import { WorkspacePage } from "@/components/layout/WorkspacePage";
import { FormFeedback, WorkspaceCard } from "@/components/ui/WorkspaceForm";
import { defaultWidths, inboxFilters, layoutRecord, preferencesRecord, themeRecord, themes, type Theme } from "./model";
import { SignatureForm } from "./SignatureForm";
import { useLocalRecord } from "./useLocalRecord";

const sections = [
  ["appearance", "Appearance"], ["inbox", "Inbox"], ["notifications", "Notifications"],
  ["signature", "Signature"], ["layout", "Layout"], ["general", "General"],
];

export function SettingsScreen() {
  return <WorkspacePage route="/settings">{(email, preferences) => <Settings email={email} preferences={preferences} />}</WorkspacePage>;
}

function Appearance() {
  const { value: current, save, issue } = useLocalRecord(themeRecord);
  const [preview, setPreview] = useState<Theme | null>(null);
  const [status, setStatus] = useState("");
  const theme = preview ?? current;

  useEffect(() => {
    if (!preview) return;
    document.documentElement.dataset.themePreview = preview;
    return () => {
      delete document.documentElement.dataset.themePreview;
    };
  }, [preview]);

  return <WorkspaceCard title="Appearance" description="Choose a theme and preview it before saving.">
    <form className="workspace-form" onSubmit={(event) => {
      event.preventDefault();
      if (save(() => theme)) {
        setPreview(null);
        setStatus("Theme saved.");
      }
    }}>
      <fieldset className="theme-options">
        <legend className="sr-only">Color theme</legend>
        {themes.map((option) => <label key={option} className="theme-option" data-theme-option={option}>
          <span className="theme-sample" aria-hidden="true"><i /><i /><i /></span>
          <span><input type="radio" name="theme" value={option} checked={theme === option}
            onChange={() => { setPreview(option); setStatus(""); }} /> {option[0].toUpperCase() + option.slice(1)}</span>
        </label>)}
      </fieldset>
      <button className="primary-button" type="submit">Save theme</button>
      <FormFeedback issue={issue} success={status} />
    </form>
  </WorkspaceCard>;
}

type Preferences = ReturnType<typeof preferencesRecord>["defaults"];

function Settings({ email, preferences }: {
  email: string;
  preferences: ReturnType<typeof useLocalRecord<Preferences>>;
}) {
  const { value, save, issue } = preferences;
  const layout = useLocalRecord(layoutRecord(email));
  const [resetStatus, setResetStatus] = useState("");
  type Width = keyof typeof defaultWidths;
  function reset(width?: Width) {
    const saved = layout.save((current) => width ? { ...current, [width]: defaultWidths[width] } : defaultWidths);
    setResetStatus(saved ? (width ? "Panel width reset." : "Layout widths reset.") : "");
  }

  return <>
    <nav className="settings-index" aria-label="Settings sections">
      {sections.map(([id, label]) => <a key={id} href={"#" + id}>{label}</a>)}
    </nav>
    <FormFeedback issue={issue} />
    <div className="workspace-stack">
      <div id="appearance"><Appearance /></div>
      <div id="inbox"><WorkspaceCard title="Inbox preferences" description="These preferences take effect when you return to the mailbox.">
        <div className="workspace-form settings-fields">
          <label>Density <select value={value.density} onChange={(event) => {
            const density = event.target.value === "compact" ? "compact" : "comfortable";
            save((current) => ({ ...current, density }));
          }}><option value="comfortable">Comfortable</option><option value="compact">Compact</option></select></label>
          <label>Default inbox filter <select value={value.filter} onChange={(event) => {
            const selected = inboxFilters.find(({ value }) => value === event.target.value);
            if (selected) save((current) => ({ ...current, filter: selected.value }));
          }}>{inboxFilters.map(({ value, label }) => <option key={value} value={value}>{label}</option>)}</select></label>
          <label className="workspace-check"><input type="checkbox" checked={value.preview} onChange={(event) => {
            const preview = event.target.checked;
            save((current) => ({ ...current, preview }));
          }} /> Show message previews</label>
        </div>
      </WorkspaceCard></div>
      <div id="notifications"><WorkspaceCard title="Notifications" description="These demo preferences are saved in this browser. Brandzyla Mail does not request permissions or send notifications in this demo.">
        <div className="workspace-form settings-fields">
          {([["newMail", "New mail"], ["reminders", "Scheduled message reminders"], ["sound", "Play a sound"], ["desktop", "Desktop notifications"]] as const)
            .map(([field, label]) => <label className="workspace-check" key={field}><input type="checkbox" checked={value[field]}
              onChange={(event) => {
                const checked = event.target.checked;
                save((current) => ({ ...current, [field]: checked }));
              }} /> {label}</label>)}
        </div>
      </WorkspaceCard></div>
      <div id="signature"><SignatureForm value={value} save={(signature) => save((current) => ({ ...current, ...signature }))} /></div>
      <div id="layout"><WorkspaceCard title="Layout" description="Restore panel widths or change inbox density back to Comfortable.">
        <p className="workspace-muted">The mailbox starts with an expanded message list. The reader opens when you select a message.</p>
        <div className="workspace-actions">
          <button className="secondary-button" onClick={() => reset("sidebar")}>Reset sidebar width</button>
          <button className="secondary-button" onClick={() => reset("list")}>Reset email list width</button>
          <button className="secondary-button" onClick={() => reset()}>Reset layout</button>
          <button className="secondary-button" onClick={() => {
            const saved = save((current) => ({ ...current, density: "comfortable" }));
            setResetStatus(saved ? "Inbox density reset." : "");
          }}>Reset inbox density</button>
        </div>
        <FormFeedback issue={layout.issue} success={resetStatus} />
      </WorkspaceCard></div>
      <div id="general"><WorkspaceCard title="General preferences">
        <div className="workspace-form settings-fields">
          <label>Date format <select value={value.dateFormat} onChange={(event) => {
            const dateFormat = event.target.value === "numeric" ? "numeric" : "short";
            save((current) => ({ ...current, dateFormat }));
          }}><option value="short">Dec 9</option><option value="numeric">12/09/2026</option></select></label>
          <label>Time format <select value={value.timeFormat} onChange={(event) => {
            const timeFormat = event.target.value === "24" ? "24" : "12";
            save((current) => ({ ...current, timeFormat }));
          }}><option value="12">12-hour</option><option value="24">24-hour</option></select></label>
        </div>
        <label className="workspace-check"><input type="checkbox" checked={value.smartCompose} onChange={(event) => {
          const smartCompose = event.target.checked;
          save((current) => ({ ...current, smartCompose }));
        }} /> Smart Compose: suggest how a sentence continues while you write</label>
        <p className="workspace-muted">Interface language: English.</p>
      </WorkspaceCard></div>
    </div>
  </>;
}
