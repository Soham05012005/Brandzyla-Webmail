import { useEffect, useRef, useState } from "react";
import { Icon } from "@/components/ui/Icon";
import type { MailLabel } from "@/features/mail/types";

const colors: MailLabel["color"][] = ["navy", "blue", "violet", "green", "orange"];

type Props = {
  labels: MailLabel[];
  selected: string[] | null;
  storageIssue: string;
  onRetrySave: () => boolean;
  onClose: () => void;
  onCreate: (name: string, color: MailLabel["color"]) => void;
  onDelete: (id: string) => void;
  onToggle: (id: string) => void;
};

export function LabelDialog({ labels, selected, storageIssue, onRetrySave, onClose, onCreate, onDelete, onToggle }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const closeButton = useRef<HTMLButtonElement>(null);
  const [name, setName] = useState("");
  const [color, setColor] = useState<MailLabel["color"]>("navy");
  const [duplicate, setDuplicate] = useState(false);

  useEffect(() => {
    const element = dialog.current;
    element?.showModal();
    return () => element?.close();
  }, []);

  function close() {
    dialog.current?.close();
    onClose();
  }

  return (
    <dialog ref={dialog} className="label-dialog" aria-labelledby="label-dialog-title"
      onCancel={(event) => { event.preventDefault(); close(); }}>
      <div className="label-dialog-heading">
        <h2 id="label-dialog-title">{selected ? "Label message" : "Add label"}</h2>
        <button ref={closeButton} type="button" className="icon-button" aria-label="Close labels" onClick={close}>
          <Icon name="close" />
        </button>
      </div>
      {storageIssue && (
        <div>
          <p className="form-error" role="alert">{storageIssue}</p>
          <button type="button" className="secondary-button" onClick={() => {
            if (onRetrySave()) closeButton.current?.focus();
          }}>Retry saving</button>
        </div>
      )}
      {selected ? (
        <>
          <div className="label-picker">
            {labels.map((label) => (
              <label key={label.id}>
                <input type="checkbox" checked={selected.includes(label.id)}
                  onChange={() => onToggle(label.id)} />
                <span className={`label-icon label-${label.color}`}><Icon name="label" size={16} /></span>
                {label.name}
              </label>
            ))}
          </div>
          <button type="button" className="primary-button" onClick={close}>Done</button>
        </>
      ) : (
        <form onSubmit={(event) => {
          event.preventDefault();
          const trimmed = name.trim();
          if (!trimmed) return;
          if (labels.some((label) => label.name.toLowerCase() === trimmed.toLowerCase())) {
            setDuplicate(true);
            return;
          }
          dialog.current?.close();
          onCreate(trimmed, color);
        }}>
          <label htmlFor="label-name">Label name</label>
          <input id="label-name" value={name} maxLength={30} required
            aria-invalid={duplicate} aria-describedby={duplicate ? "label-error" : undefined}
            onChange={(event) => { setName(event.target.value); setDuplicate(false); }} />
          {duplicate && <p id="label-error" role="alert">A label with that name already exists.</p>}
          <fieldset>
            <legend>Color</legend>
            <div className="label-colors">
              {colors.map((option) => (
                <label key={option} className={`label-color label-${option}`}>
                  <input type="radio" name="label-color" value={option} aria-label={option}
                    checked={color === option} onChange={() => setColor(option)} />
                  {color === option && <Icon name="check" size={17} />}
                </label>
              ))}
            </div>
          </fieldset>
          <button type="submit" className="primary-button" disabled={!name.trim()}>Create label</button>
          {labels.length > 0 && <ul className="label-management" aria-label="Manage labels">
            {labels.map((label) => <li key={label.id}>
              <span>{label.name}</span>
              <button type="button" className="icon-button" aria-label={`Delete label ${label.name}`} onClick={() => {
                if (window.confirm(`Delete the label “${label.name}” and remove it from its messages?`)) onDelete(label.id);
              }}><Icon name="trash" size={16} /></button>
            </li>)}
          </ul>}
        </form>
      )}
    </dialog>
  );
}
