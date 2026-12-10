import { useState, type RefObject } from "react";
import type { Contact } from "./storage";

export function RecipientInput({ id, inputRef, initial, disabled, required, contacts, invalid, onEdit, onCommit }: {
  id: string;
  inputRef: RefObject<HTMLInputElement | null>;
  initial?: string;
  disabled?: boolean;
  required?: boolean;
  contacts: Contact[];
  invalid: boolean;
  onEdit: () => void;
  onCommit: (changed?: boolean) => void;
}) {
  const [term, setTerm] = useState("");
  const [focused, setFocused] = useState(false);
  const [active, setActive] = useState(-1);
  const matches = term ? contacts.filter(({ name, email }) => [name, email].some((value) => value.toLowerCase().includes(term))).slice(0, 5) : [];
  const open = focused && !disabled && matches.length > 0;

  function refresh(value: string) {
    setTerm((value.split(",").at(-1) ?? "").trim().toLowerCase());
    setActive(-1);
  }

  function choose(contact: Contact) {
    const input = inputRef.current;
    if (!input) return;
    const previous = input.value.split(",").slice(0, -1).map((part) => part.trim()).filter(Boolean);
    if (!previous.some((address) => address.toLowerCase() === contact.email.toLowerCase())) previous.push(contact.email);
    input.value = previous.join(", ");
    setTerm("");
    setActive(-1);
    onEdit();
    onCommit(true);
  }

  return <div className="recipient-input">
    <input ref={inputRef} id={id} type="email" multiple autoComplete="off" role="combobox"
      aria-autocomplete="list" aria-expanded={open} aria-controls={id + "-suggestions"}
      aria-activedescendant={open && matches[active] ? id + "-option-" + active : undefined}
      aria-invalid={invalid || undefined} aria-describedby={invalid ? "compose-notice" : undefined}
      defaultValue={initial} placeholder={required ? "Recipients" : undefined} disabled={disabled} required={required}
      onChange={(event) => { refresh(event.target.value); onEdit(); }} onFocus={(event) => {
        setFocused(true);
        const last = event.target.value.split(",").at(-1)?.trim().toLowerCase();
        if (!contacts.some(({ email }) => email.toLowerCase() === last)) refresh(event.target.value);
      }} onBlur={() => { setFocused(false); setActive(-1); onCommit(); }}
      onKeyDown={(event) => {
        if (!open) return;
        if (event.key === "ArrowDown" || event.key === "ArrowUp") {
          event.preventDefault();
          setActive((current) => event.key === "ArrowDown"
            ? (current + 1) % matches.length
            : current <= 0 ? matches.length - 1 : current - 1);
        }
        if (event.key === "Enter" && matches[active]) {
          event.preventDefault();
          choose(matches[active]);
        }
        if (event.key === "Escape") {
          event.preventDefault();
          event.stopPropagation();
          setTerm("");
          setActive(-1);
        }
      }} />
    <ul id={id + "-suggestions"} role="listbox" aria-label="Matching contacts" className="recipient-suggestions" hidden={!open}>
      {matches.map((contact, index) => <li id={id + "-option-" + index} key={contact.id} role="option"
        aria-selected={active === index} onMouseDown={(event) => event.preventDefault()} onClick={() => choose(contact)}>
        <strong>{contact.name}</strong><span>{contact.email}</span>
      </li>)}
    </ul>
  </div>;
}
