"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { WorkspacePage } from "@/components/layout/WorkspacePage";
import { FormFeedback, WorkspaceCard } from "@/components/ui/WorkspaceForm";
import { Icon } from "@/components/ui/Icon";
import { useLocalRecord } from "@/features/preferences/useLocalRecord";
import { newMailId } from "@/features/mail/drafts";
import { blankContact, contactsRecord, contactLimits, validateContactFields, type Contact, type ContactFields } from "./storage";

const fields = [
  ["name", "Full name", "text"], ["email", "Email address", "email"],
  ["company", "Company", "text"], ["phone", "Phone number", "tel"],
] as const;

export function ContactsScreen() {
  return <WorkspacePage route="/contacts">{(email) => <Contacts email={email} />}</WorkspacePage>;
}

function ContactEditor({ contact, existing, contacts, onSave, onCancel }: {
  contact: Contact;
  existing: boolean;
  contacts: Contact[];
  onSave: (value: Contact) => boolean;
  onCancel: () => void;
}) {
  const [draft, setDraft] = useState<ContactFields>(contact);
  const [errors, setErrors] = useState({ name: "", email: "" });
  const [failed, setFailed] = useState(false);
  const nameField = useRef<HTMLInputElement>(null);

  useEffect(() => { nameField.current?.focus(); }, []);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const next = { ...draft, id: contact.id, name: draft.name.trim(), email: draft.email.trim(),
      company: draft.company.trim(), phone: draft.phone.trim(), notes: draft.notes.trim() };
    const issues = validateContactFields(next);
    if (!issues.email && contacts.some(({ email, id }) => id !== next.id && email.toLowerCase() === next.email.toLowerCase())) {
      issues.email = "A contact already uses this email address.";
    }
    setErrors(issues);
    if (issues.name || issues.email) {
      event.currentTarget.querySelector<HTMLInputElement>(issues.name ? "#contact-name" : "#contact-email")?.focus();
      return;
    }
    setFailed(!onSave(next));
  }

  return <WorkspaceCard title={existing ? "Edit contact" : "Add contact"}>
    <form className="workspace-form" onSubmit={submit} noValidate>
      {fields.map(([field, label, type]) => {
        const error = field === "name" || field === "email" ? errors[field] : "";
        return <label key={field}>{label}
          <input id={"contact-" + field} ref={field === "name" ? nameField : undefined}
            value={draft[field]} type={type} required={field === "name" || field === "email"}
            maxLength={contactLimits[field]} aria-invalid={Boolean(error)} aria-describedby={error ? "contact-error-" + field : undefined}
            onChange={(event) => {
              setDraft({ ...draft, [field]: event.target.value });
              if (error) setErrors({ ...errors, [field]: "" });
            }} />
          {error && <span id={"contact-error-" + field} className="form-error" role="alert">{error}</span>}
        </label>;
      })}
      <label>Notes <textarea rows={3} maxLength={contactLimits.notes} value={draft.notes}
        onChange={(event) => setDraft({ ...draft, notes: event.target.value })} /></label>
      <div className="workspace-actions"><button className="primary-button" type="submit">Save contact</button>
        <button className="secondary-button" type="button" onClick={onCancel}>Cancel</button></div>
      <FormFeedback issue={failed ? "Couldn’t save this contact. Your edits are still open." : undefined} />
    </form>
  </WorkspaceCard>;
}

function Contacts({ email }: { email: string }) {
  const { value: contacts, issue, save } = useLocalRecord(contactsRecord(email));
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<string | null>(null);
  const [editing, setEditing] = useState<Contact | null>(null);
  const [success, setSuccess] = useState("");
  const addButton = useRef<HTMLButtonElement>(null);
  const editButton = useRef<HTMLButtonElement>(null);
  const contact = contacts.find(({ id }) => id === selected);
  const term = query.trim().toLowerCase();
  const matches = contacts.filter((item) => [item.name, item.email, item.company, item.phone].some((field) => field.toLowerCase().includes(term)))
    .sort((first, second) => first.name.localeCompare(second.name));

  function saveContact(next: Contact) {
    if (!save((current) => [...current.filter(({ id }) => id !== next.id), next])) return false;
    setEditing(null);
    setSelected(next.id);
    setQuery("");
    setSuccess("Contact saved.");
    requestAnimationFrame(() => editButton.current?.focus());
    return true;
  }

  return <div className="contacts-grid">
    <WorkspaceCard title="Address book">
      <div className="contacts-toolbar">
        <input className="workspace-input" type="search" aria-label="Search contacts" placeholder="Search contacts" value={query}
          onChange={(event) => setQuery(event.target.value)} />
        <button className="primary-button" type="button" ref={addButton} onClick={() => {
          setSuccess("");
          setEditing({ ...blankContact, id: newMailId("contact") });
        }}><Icon name="plus" size={17} /> Add contact</button>
      </div>
      <FormFeedback issue={issue} success={success} />
      {matches.length ? <ul className="contact-list">
        {matches.map((item) => <li key={item.id}><button className="contact-row" type="button"
          aria-current={selected === item.id && !editing ? "true" : undefined}
          onClick={() => { setSelected(item.id); setEditing(null); setSuccess(""); }}>
          <span className="contact-avatar" aria-hidden="true">{item.name.slice(0, 2).toUpperCase()}</span>
          <span><strong>{item.name}</strong><small>{item.email}</small></span>
        </button></li>)}
      </ul> : <div className="workspace-empty"><Icon name="user" size={27} /><h3>{term ? "No matching contacts" : "No contacts yet"}</h3>
        <p>{term ? "Try another name or email address." : "Add a contact to see suggestions when you compose a message."}</p></div>}
    </WorkspaceCard>
    {editing ? <ContactEditor key={editing.id} contact={editing} contacts={contacts}
      existing={contacts.some(({ id }) => id === editing.id)} onSave={saveContact} onCancel={() => {
        const trigger = contact?.id === editing.id ? editButton : addButton;
        setEditing(null);
        requestAnimationFrame(() => trigger.current?.focus());
      }} />
      : contact ? <WorkspaceCard title={contact.name}>
        <dl className="contact-details">
          {fields.slice(1).map(([field, label]) => <div key={field}><dt>{label}</dt><dd>{contact[field] || "—"}</dd></div>)}
          <div><dt>Notes</dt><dd>{contact.notes || "—"}</dd></div>
        </dl>
        <div className="workspace-actions">
          <button className="secondary-button" type="button" ref={editButton}
            onClick={() => { setEditing(contact); setSuccess(""); }}>Edit contact</button>
          <button className="secondary-button" type="button" onClick={() => {
            if (!window.confirm(`Delete ${contact.name} from your address book?`)) return;
            setSuccess("");
            if (save((current) => current.filter(({ id }) => id !== contact.id))) {
              setSelected(null);
              setSuccess("Contact deleted.");
              addButton.current?.focus();
            }
          }}>Delete contact</button>
        </div>
      </WorkspaceCard> : <WorkspaceCard title="Contact details"><p className="workspace-muted">Select a contact to view their details.</p></WorkspaceCard>}
  </div>;
}
