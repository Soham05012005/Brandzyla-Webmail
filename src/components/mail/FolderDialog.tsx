import { useEffect, useRef, useState, type FormEvent } from "react";
import { Icon } from "@/components/ui/Icon";
import { maxFolderNameLength, type FolderOperation } from "@/features/mail/folders";
import type { CustomFolder, Message } from "@/features/mail/types";

export type FolderDialogMode =
  | { kind: "create"; id: string }
  | { kind: "rename"; folder: CustomFolder }
  | { kind: "move"; message: Message };

export function FolderDialog({ mode, folders, onClose, onSubmit }: {
  mode: FolderDialogMode;
  folders: CustomFolder[];
  onClose: (operation?: FolderOperation) => void;
  onSubmit: (operation: FolderOperation) => { message: string; retryable?: boolean } | null;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [name, setName] = useState(mode.kind === "rename" ? mode.folder.name : "");
  const [destination, setDestination] = useState("");
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState<ReturnType<typeof onSubmit>>(null);
  const title = mode.kind === "move" ? "Move to folder"
    : mode.kind === "create" ? "Create folder" : deleting ? "Delete folder" : "Rename folder";
  const nameError = error && !error.retryable && !deleting && mode.kind !== "move";

  useEffect(() => {
    const element = dialog.current;
    element?.showModal();
    return () => element?.close();
  }, []);

  useEffect(() => {
    dialog.current?.querySelector<HTMLElement>("[data-initial-focus]")?.focus();
  }, [deleting]);

  function close(operation?: FolderOperation) {
    dialog.current?.close();
    onClose(operation);
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    let operation: FolderOperation;
    if (mode.kind === "move") {
      if (!destination) {
        setError({ message: "Choose a destination folder." });
        return;
      }
      operation = { kind: "move", messageId: mode.message.id,
        folderId: destination === "original" ? null : destination.slice("custom:".length) };
    } else if (mode.kind === "rename") {
      operation = deleting ? { kind: "delete", id: mode.folder.id } : { kind: "rename", id: mode.folder.id, name };
    } else {
      operation = { kind: "create", id: mode.id, name };
    }
    const result = onSubmit(operation);
    if (result) setError(result);
    else close(operation);
  }

  return (
    <dialog ref={dialog} className="label-dialog folder-dialog" aria-labelledby="folder-dialog-title"
      onCancel={(event) => { event.preventDefault(); close(); }}>
      <div className="label-dialog-heading">
        <h2 id="folder-dialog-title">{title}</h2>
        <button type="button" className="icon-button" aria-label="Close folder dialog" onClick={() => close()}>
          <Icon name="close" />
        </button>
      </div>
      <form onSubmit={submit}>
        {mode.kind === "move" ? (
          <>
            <label htmlFor="folder-destination">Destination</label>
            <select id="folder-destination" value={destination} data-initial-focus
              aria-describedby={error ? "folder-error" : undefined}
              onChange={(event) => { setDestination(event.target.value); setError(null); }}>
              <option value="" disabled>Choose a folder</option>
              {mode.message.customFolderId && <option value="original">{mode.message.folder} (original folder)</option>}
              {folders.filter(({ id }) => id !== mode.message.customFolderId).map(({ id, name }) => (
                <option key={id} value={`custom:${id}`}>{name}</option>
              ))}
            </select>
          </>
        ) : deleting && mode.kind === "rename" ? (
          <p className="folder-delete-description">
            Delete “{mode.folder.name}”? Its emails will return to their original Inbox or Sent location.
            Archived, spam and trashed emails will stay in their current views.
          </p>
        ) : (
          <>
            <label htmlFor="custom-folder-name">Folder name</label>
            <input id="custom-folder-name" value={name} maxLength={maxFolderNameLength} data-initial-focus
              aria-required="true" aria-invalid={Boolean(nameError)} aria-describedby={error ? "folder-error" : undefined}
              onChange={(event) => { setName(event.target.value); setError(null); }} />
          </>
        )}
        {error && <p id="folder-error" role="alert">{error.message}</p>}
        <div className="folder-dialog-actions">
          {mode.kind === "rename" && !deleting && (
            <button type="button" className="secondary-button" onClick={() => { setDeleting(true); setError(null); }}>
              Delete folder
            </button>
          )}
          <button type="button" className="secondary-button" data-initial-focus={deleting || undefined}
            onClick={() => close()}>Cancel</button>
          <button type="submit" className={deleting ? "secondary-button folder-delete-button" : "primary-button"}>
            {error?.retryable ? "Retry saving" : mode.kind === "move" ? "Move email" : deleting ? "Delete folder"
              : mode.kind === "rename" ? "Save name" : "Create folder"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
