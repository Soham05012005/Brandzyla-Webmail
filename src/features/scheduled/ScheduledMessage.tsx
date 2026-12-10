import { useEffect, useRef, useState, type FormEvent } from "react";
import { recipients, validRecipients } from "@/features/mail/drafts";
import type { Message } from "@/features/mail/types";

export type ScheduleUpdate = Pick<Message, "dateTime"> & Partial<Pick<Message, "recipients" | "subject" | "body" | "preview">>;
export type ScheduleActions = {
  save: (id: string, update: ScheduleUpdate) => boolean;
  move: (id: string, action: "cancel" | "delete") => boolean;
};

function localDateTime(value: string) {
  const date = new Date(value + "Z");
  return new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
}

export function ScheduledMessage({ message, timestamp, actions }: {
  message: Message;
  timestamp: string;
  actions: ScheduleActions;
}) {
  const [mode, setMode] = useState<"edit" | "reschedule" | null>(null);
  const [error, setError] = useState("");
  const firstField = useRef<HTMLInputElement>(null);
  const editButton = useRef<HTMLButtonElement>(null);
  const rescheduleButton = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (mode) firstField.current?.focus();
  }, [mode]);

  function close() {
    const trigger = mode === "reschedule" ? rescheduleButton : editButton;
    setError("");
    setMode(null);
    requestAnimationFrame(() => trigger.current?.focus());
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const date = new Date(String(form.get("date")));
    if (!Number.isFinite(date.getTime())) {
      setError("Enter a valid scheduled date and time.");
      return;
    }
    const to = String(form.get("to") ?? "");
    if (mode === "edit" && (!to.trim() || !validRecipients(to))) {
      setError("Enter valid recipient addresses separated by commas.");
      return;
    }
    const text = String(form.get("body") ?? "");
    const body = text === message.body.join("\n") ? null : text.split("\n");
    const update = mode === "edit" ? {
      recipients: recipients(to), subject: String(form.get("subject") ?? "").trim(),
      ...(body ? { body, preview: body.join(" ").trim() } : {}),
    } : {};
    if (actions.save(message.id, { ...update, dateTime: date.toISOString().slice(0, -1) })) close();
    else setError("Couldn’t save the scheduled message. Your edits are still open.");
  }

  return <section className="scheduled-card" aria-label="Manage scheduled message">
    <div className="scheduled-info"><span className="demo-chip">Demo scheduled</span><time dateTime={message.dateTime + "Z"}>{timestamp}</time></div>
    <p>This message is stored locally. No email will be delivered at the scheduled time.</p>
    {mode ? <form className="workspace-form" key={mode} noValidate onSubmit={submit}>
      {mode === "edit" && <>
        <label>To <input ref={firstField} name="to" type="email" multiple defaultValue={message.recipients?.join(", ")} required /></label>
        <label>Subject <input name="subject" defaultValue={message.subject} maxLength={500} /></label>
        <label>Message <textarea name="body" rows={4} defaultValue={message.body.join("\n")} /></label>
      </>}
      <label>Scheduled date and time <input ref={mode === "reschedule" ? firstField : undefined}
        name="date" type="datetime-local" required defaultValue={localDateTime(message.dateTime)} /></label>
      <div className="workspace-actions"><button className="primary-button" type="submit">{mode === "edit" ? "Save changes" : "Save schedule"}</button>
        <button className="secondary-button" type="button" onClick={close}>Back</button></div>
    </form> : <div className="workspace-actions">
      <button className="secondary-button" type="button" ref={editButton} onClick={() => { setError(""); setMode("edit"); }}>Edit scheduled email</button>
      <button className="secondary-button" type="button" ref={rescheduleButton} onClick={() => { setError(""); setMode("reschedule"); }}>Reschedule</button>
      <button className="secondary-button" type="button" onClick={() => {
        if (window.confirm("Cancel this schedule and move the message to Drafts?") && !actions.move(message.id, "cancel")) {
          setError("Couldn’t cancel this schedule. The message is still scheduled.");
        }
      }}>Cancel schedule</button>
      <button className="secondary-button" type="button" onClick={() => {
        if (window.confirm("Move this scheduled message to Trash?") && !actions.move(message.id, "delete")) {
          setError("Couldn’t move the scheduled message. Try again.");
        }
      }}>Delete scheduled email</button>
    </div>}
    {error && <p className="form-error" role="alert">{error}</p>}
  </section>;
}
