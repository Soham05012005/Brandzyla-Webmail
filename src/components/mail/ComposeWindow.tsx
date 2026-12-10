import { useEffect, useEffectEvent, useImperativeHandle, useRef, useState, type ClipboardEvent, type Ref } from "react";
import { Icon, type IconName } from "@/components/ui/Icon";
import { editorHtml, editorText } from "@/features/compose-assist/ghost";
import { useSmartCompose } from "@/features/compose-assist/useSmartCompose";
import { RecipientInput } from "@/features/contacts/RecipientInput";
import type { Contact } from "@/features/contacts/storage";
import { meaningful, newMailId, normalizeRecipientFields, sanitizeMailHtml, validRecipients } from "@/features/mail/drafts";
import { loadAttachment, saveAttachment, type StoredAttachment } from "@/features/mail/storage/attachment-storage";
import type { ComposeContent, ComposeSeed } from "@/features/mail/types";
import { preferencesRecord } from "@/features/preferences/model";
import { useLocalRecord } from "@/features/preferences/useLocalRecord";
import { useOnline } from "@/features/pwa/PwaRuntime";
import { AttachmentList } from "./AttachmentList";

export type ComposeMode = { size: "normal" | "maximized"; minimized: boolean };
export type SaveResult = "idle" | "saved" | "unsaved" | "conflict";
export type ComposeControls = { flush: () => SaveResult; attaching: () => boolean };
const recipientNames = ["to", "cc", "bcc"] as const;

const formatting = [
  { icon: "bold", label: "Bold", command: "bold" },
  { icon: "italic", label: "Italic", command: "italic" },
  { icon: "underline", label: "Underline", command: "underline" },
  { icon: "list", label: "Bulleted list", command: "insertUnorderedList" },
  { icon: "format", label: "Clear formatting", command: "removeFormat" },
] satisfies { icon: IconName; label: string; command: string }[];

export function ComposeWindow({
  seed, existing, initialSaveResult, mode, from, contacts, signatureOnly, mobileBreakpoint, labelDialogOpen, controlsRef, onMode, onClose,
  onSave, onSend, onDiscard, onSaveCopy,
}: {
  seed: ComposeSeed;
  existing: boolean;
  initialSaveResult: Exclude<SaveResult, "conflict">;
  mode: ComposeMode;
  from: string;
  contacts: Contact[];
  signatureOnly: boolean;
  mobileBreakpoint: string;
  labelDialogOpen: boolean;
  controlsRef: Ref<ComposeControls>;
  onMode: (mode: ComposeMode) => void;
  onClose: () => void;
  onSave: (content: ComposeContent) => SaveResult;
  onSend: (content: ComposeContent) => SaveResult;
  onDiscard: () => void;
  onSaveCopy: (content: ComposeContent) => void;
}) {
  const online = useOnline();
  const { value: { smartCompose } } = useLocalRecord(preferencesRecord(from));
  const [cc, setCc] = useState(Boolean(seed.cc));
  const [bcc, setBcc] = useState(Boolean(seed.bcc));
  const files = useRef(seed.files ?? []);
  const [attachments, setAttachments] = useState(seed.files ?? []);
  const [available, setAvailable] = useState(() => new Map<string, StoredAttachment>());
  const attaching = useRef(false);
  const [attachmentBusy, setAttachmentBusy] = useState(false);
  const sending = useRef(false);
  const [sendFailed, setSendFailed] = useState(false);
  const timer = useRef<number | undefined>(undefined);
  const dirty = useRef(initialSaveResult === "unsaved");
  const lastResult = useRef<SaveResult>(initialSaveResult);
  const [saveState, setSaveState] = useState<SaveResult | "pending">(
    !existing && !signatureOnly && (seed.to || seed.subject || seed.body) ? "pending" : initialSaveResult,
  );
  const [confirmDiscard, setConfirmDiscard] = useState(false);
  const discardCancel = useRef<HTMLButtonElement>(null);
  const discardTrigger = useRef<HTMLButtonElement>(null);
  const [status, setStatus] = useState("");
  const [invalidRecipient, setInvalidRecipient] = useState<typeof recipientNames[number] | null>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const heading = useRef<HTMLButtonElement>(null);
  const toField = useRef<HTMLInputElement>(null);
  const ccField = useRef<HTMLInputElement>(null);
  const bccField = useRef<HTMLInputElement>(null);
  const subjectField = useRef<HTMLInputElement>(null);
  const editor = useRef<HTMLDivElement>(null);
  const visibleBody = useRef(seed.body ?? "");
  const fileInput = useRef<HTMLInputElement>(null);
  const selection = useRef<Range | null>(null);
  const lastFocused = useRef<HTMLElement>(null);
  const { minimized, size } = mode;
  const checkingAttachments = attachments.some(({ id }) => !available.has(id));
  const unstoredAttachments = attachments.filter(({ id }) => {
    const attachment = available.get(id);
    return attachment === null || attachment?.temporary;
  });
  const retryableAttachments = unstoredAttachments.filter(({ id }) => available.get(id)?.temporary);
  const recipientError = invalidRecipient === "to" ? "Enter a valid To address. Separate multiple addresses with commas."
    : invalidRecipient ? `Enter valid ${invalidRecipient.toUpperCase()} addresses separated by commas.` : "";

  useEffect(() => {
    if (!seed.files?.length) return;
    let active = true;
    void Promise.all(seed.files.map(async (file) => [file.id, await loadAttachment(file)] as const)).then((results) => {
      if (active) setAvailable((current) => new Map([...results, ...current]));
    });
    return () => { active = false; };
  }, [seed.files]);

  function addresses() {
    return normalizeRecipientFields({
      to: toField.current?.value ?? "",
      cc: ccField.current?.value ?? "",
      bcc: bccField.current?.value ?? "",
    });
  }

  function content(): ComposeContent {
    if (editor.current?.getClientRects().length) visibleBody.current = editorText(editor.current);
    return {
      ...addresses(),
      subject: subjectField.current?.value ?? "",
      body: visibleBody.current,
      html: sanitizeMailHtml(editor.current ? editorHtml(editor.current) : ""),
      files: files.current,
    };
  }

  function flush(): SaveResult {
    window.clearTimeout(timer.current);
    if (!dirty.current) return lastResult.current;
    const result = onSave(content());
    dirty.current = result === "unsaved" || result === "conflict";
    lastResult.current = result;
    setSaveState(result);
    return result;
  }

  const savePending = useEffectEvent(flush);

  function scheduleSave() {
    dirty.current = true;
    setSaveState("pending");
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(flush, 400);
  }

  // Ghost text is never in the draft: content() reads the editor through editorText/editorHtml.
  const smart = useSmartCompose({
    editor, enabled: smartCompose && !minimized, getSubject: () => subjectField.current?.value ?? "", onInsert: scheduleSave,
  });

  function commitRecipients(changed = false) {
    const normalized = addresses();
    const inputs = { to: toField.current, cc: ccField.current, bcc: bccField.current };
    for (const name of recipientNames) {
      const input = inputs[name];
      if (!input || input.value === normalized[name]) continue;
      input.value = normalized[name];
      changed = true;
    }
    if (changed) scheduleSave();
  }

  function recipientInputProps(name: typeof recipientNames[number]) {
    return {
      invalid: invalidRecipient === name,
      onEdit: () => {
        if (invalidRecipient === name) setInvalidRecipient(null);
      },
    };
  }

  const initializeDraft = useEffectEvent(() => {
    if (editor.current) {
      if (seed.html !== undefined) editor.current.innerHTML = sanitizeMailHtml(seed.html);
      else editor.current.textContent = seed.body ?? "";
    }
    if (!existing && !signatureOnly && meaningful(content())) {
      dirty.current = true;
      timer.current = window.setTimeout(savePending, 400);
    }
  });

  useEffect(() => {
    initializeDraft();
    const onPageHide = () => { savePending(); };
    window.addEventListener("pagehide", onPageHide);
    return () => {
      window.removeEventListener("pagehide", onPageHide);
      window.clearTimeout(timer.current);
    };
  }, []);

  useImperativeHandle(controlsRef, () => ({ flush, attaching: () => attaching.current }));

  useEffect(() => {
    if (confirmDiscard) discardCancel.current?.focus();
  }, [confirmDiscard]);

  function close() {
    if (attaching.current) {
      setStatus("Wait for the attachment save to finish.");
      return;
    }
    if (flush() !== "conflict") onClose();
  }

  function discard() {
    if (meaningful(content())) {
      setConfirmDiscard(true);
      return;
    }
    onDiscard();
  }

  function keepDraft() {
    setConfirmDiscard(false);
    requestAnimationFrame(() => discardTrigger.current?.focus());
  }

  async function attach(selected: File[]) {
    if (selected.length === 0 || attaching.current) return;
    attaching.current = true;
    setAttachmentBusy(true);
    setStatus("");
    const results = await Promise.all(selected.map(async (file) => {
      const reference = { id: newMailId("file"), name: file.name, type: file.type, size: file.size };
      const temporary = !await saveAttachment(reference.id, file);
      return { reference, attachment: { data: file, temporary } };
    }));
    setAvailable((current) => new Map([...current, ...results.map(({ reference, attachment }) =>
      [reference.id, attachment] as const)]));
    files.current = [...files.current, ...results.map(({ reference }) => reference)];
    setAttachments(files.current);
    attaching.current = false;
    setAttachmentBusy(false);
    dirty.current = true;
    flush();
  }

  async function retryAttachments() {
    if (attaching.current || !retryableAttachments.length) return;
    attaching.current = true;
    setAttachmentBusy(true);
    const results = await Promise.all(retryableAttachments.map(async ({ id }) => {
      const attachment = available.get(id);
      if (!attachment) return [id, null] as const;
      const temporary = !await saveAttachment(id, attachment.data);
      return [id, { data: attachment.data, temporary }] as const;
    }));
    setAvailable((current) => new Map([...current, ...results]));
    attaching.current = false;
    setAttachmentBusy(false);
  }

  async function saveCopy() {
    if (attaching.current || checkingAttachments) return;
    if (files.current.length === 0) {
      onSaveCopy(content());
      return;
    }
    attaching.current = true;
    setAttachmentBusy(true);
    try {
      const copyFiles = await Promise.all(files.current.map(async (reference) => {
        const attachment = available.get(reference.id);
        if (!attachment || attachment.temporary || await loadAttachment(reference)) return reference;

        // Another tab may have removed the last saved reference while this editor held the file.
        const restored = { ...reference, id: newMailId("file") };
        await saveAttachment(restored.id, attachment.data);
        return restored;
      }));
      onSaveCopy({ ...content(), files: copyFiles });
    } finally {
      attaching.current = false;
      setAttachmentBusy(false);
    }
  }

  useEffect(() => {
    const element = dialog.current;
    if (!element || labelDialogOpen) return;
    const mobile = window.matchMedia(mobileBreakpoint);

    const syncPresentation = () => {
      const modal = mobile.matches && !minimized;
      if (element.open && element.matches(":modal") === modal) return;

      const active = document.activeElement;
      const focused = active instanceof HTMLElement && element.contains(active) ? active : lastFocused.current;
      if (element.open) element.close();
      if (modal) {
        element.setAttribute("aria-modal", "true");
        element.showModal();
      } else {
        element.removeAttribute("aria-modal");
        element.show();
      }

      if (focused?.isConnected && focused.getClientRects().length) {
        focused.focus();
      }
    };

    syncPresentation();
    mobile.addEventListener("change", syncPresentation);
    return () => mobile.removeEventListener("change", syncPresentation);
  }, [minimized, mobileBreakpoint, labelDialogOpen]);

  useEffect(() => {
    const element = dialog.current;
    const viewport = window.visualViewport;
    if (minimized || !element || !viewport) return;

    const mobile = window.matchMedia(mobileBreakpoint);
    function clearViewportSize() {
      element?.style.removeProperty("--compose-viewport-top");
      element?.style.removeProperty("--compose-viewport-height");
    }

    const fitVisibleViewport = () => {
      // Pinch zoom should keep the browser's normal panning and scrolling behavior.
      if (!mobile.matches || viewport.scale !== 1 || viewport.height >= window.innerHeight - 1) {
        clearViewportSize();
        return;
      }
      element.style.setProperty("--compose-viewport-top", `${Math.max(0, viewport.offsetTop)}px`);
      element.style.setProperty("--compose-viewport-height", `${viewport.height}px`);
    };

    fitVisibleViewport();
    viewport.addEventListener("resize", fitVisibleViewport);
    viewport.addEventListener("scroll", fitVisibleViewport);
    mobile.addEventListener("change", fitVisibleViewport);
    return () => {
      viewport.removeEventListener("resize", fitVisibleViewport);
      viewport.removeEventListener("scroll", fitVisibleViewport);
      mobile.removeEventListener("change", fitVisibleViewport);
      clearViewportSize();
    };
  }, [minimized, mobileBreakpoint]);

  useEffect(() => {
    if (minimized) heading.current?.focus();
    else toField.current?.focus();
  }, [minimized]);

  function format(command: string) {
    const range = selection.current;
    smart.dismiss();
    editor.current?.focus();
    if (range && editor.current?.contains(range.commonAncestorContainer)) {
      const currentSelection = window.getSelection();
      currentSelection?.removeAllRanges();
      currentSelection?.addRange(range);
    }
    document.execCommand(command);
    scheduleSave();
  }

  function pastePlainText(event: ClipboardEvent<HTMLDivElement>) {
    const clipboard = event.clipboardData;
    const plainText = clipboard?.getData("text/plain");
    // The native plain-text path keeps the browser's normal editing history.
    if (plainText && clipboard.types.length === 1 && clipboard.types[0] === "text/plain") return;

    event.preventDefault();
    const currentSelection = window.getSelection();
    if (!plainText || !currentSelection) return;

    const field = event.currentTarget;
    const range = currentSelection.rangeCount ? currentSelection.getRangeAt(0) : document.createRange();
    if (!field.contains(range.commonAncestorContainer)) {
      range.selectNodeContents(field);
      range.collapse(false);
      currentSelection.removeAllRanges();
      currentSelection.addRange(range);
    }

    const text = plainText.replace(/\r\n?/g, "\n");
    // A native edit preserves undo and redo when the clipboard also contains HTML.
    if (document.activeElement === field) {
      try {
        if (document.execCommand?.("insertText", false, text)) {
          scheduleSave();
          return;
        }
      } catch {
        // Fall back to inserting text without applying clipboard markup.
      }
    }

    const inserted = document.createTextNode(text);
    range.deleteContents();
    range.insertNode(inserted);
    range.setStart(inserted, inserted.length);
    range.collapse(true);
    currentSelection.removeAllRanges();
    currentSelection.addRange(range);
    scheduleSave();
  }

  return (
    <dialog ref={dialog} className="compose-window" data-mode={minimized ? "minimized" : size} aria-labelledby="compose-title"
      onFocusCapture={(event) => { lastFocused.current = event.target; }}
      onCancel={(event) => {
        event.preventDefault();
        if (smart.escapeHandled()) return;
        if (confirmDiscard) keepDraft();
        else close();
      }}
      onKeyDown={(event) => {
        const modal = event.currentTarget.matches(":modal");
        if (event.key === "Escape" && !modal) {
          event.stopPropagation();
          if (confirmDiscard) keepDraft();
          else close();
        }
        if (event.key !== "Tab" || !modal) return;

        const controls = Array.from(event.currentTarget.querySelectorAll<HTMLElement>(
          'button:enabled, input:enabled, [contenteditable="true"]'
        )).filter((control) => control.getClientRects().length > 0);
        const first = controls[0];
        const last = controls.at(-1);
        const boundary = event.shiftKey ? first : last;
        const destination = event.shiftKey ? last : first;
        if (destination && document.activeElement === boundary) {
          event.preventDefault();
          destination.focus();
        }
      }}>
      <header className="compose-heading">
        {minimized ? (
          <button ref={heading} type="button" id="compose-title" className="compose-restore-title"
            onClick={() => onMode({ ...mode, minimized: false })} aria-label="Restore compose window"><Icon name="compose" size={16} /> New message</button>
        ) : (
          <div className="compose-title-group">
            <h2 id="compose-title">New message</h2>
            <span>From {from}</span>
          </div>
        )}
        <div className="compose-controls">
          <button type="button" className="icon-button"
            aria-label={minimized ? "Restore compose" : "Minimize compose"}
            title={minimized ? "Restore" : "Minimize"}
            onClick={() => {
              if (!minimized) flush();
              onMode({ ...mode, minimized: !minimized });
            }}>
            <Icon name={minimized ? "restore" : "minus"} size={16} />
          </button>
          {!minimized && (
            <button type="button" className="icon-button compose-maximize"
              aria-label={size === "maximized" ? "Restore compose size" : "Maximize compose"}
              title={size === "maximized" ? "Restore size" : "Maximize"}
              onClick={() => onMode({ ...mode, size: size === "maximized" ? "normal" : "maximized" })}>
              <Icon name={size === "maximized" ? "restore" : "maximize"} size={16} />
            </button>
          )}
          <button type="button" className="icon-button" aria-label="Close compose" title="Close"
            onClick={close}><Icon name="close" size={17} /></button>
        </div>
      </header>
      <form className="compose-form" hidden={minimized} noValidate onInput={scheduleSave} onSubmit={(event) => {
        event.preventDefault();
        if (!navigator.onLine || sending.current || attaching.current || confirmDiscard) return;
        if (checkingAttachments || unstoredAttachments.length) {
          setStatus("Store or remove unavailable attachments before sending.");
          return;
        }
        const current = content();
        const invalid = recipientNames.find((name) => !validRecipients(current[name]) || (name === "to" && !current.to));
        setInvalidRecipient(invalid ?? null);
        if (invalid) {
          if (invalid === "cc") setCc(true);
          if (invalid === "bcc") setBcc(true);
          const field = { to: toField, cc: ccField, bcc: bccField }[invalid];
          requestAnimationFrame(() => field.current?.focus());
          return;
        }
        commitRecipients();
        setStatus("");
        sending.current = true;
        const result = onSend(current);
        if (result === "saved") {
          window.clearTimeout(timer.current);
          dirty.current = false;
          return;
        }
        sending.current = false;
        setSendFailed(result === "unsaved");
        if (result === "conflict") {
          window.clearTimeout(timer.current);
          dirty.current = true;
          lastResult.current = result;
          setSaveState(result);
        }
      }}>
        <div className="compose-field">
          <label htmlFor="compose-to">To</label>
          <RecipientInput inputRef={toField} id="compose-to" initial={seed.to} contacts={contacts}
            required onCommit={commitRecipients} {...recipientInputProps("to")} />
          <div className="compose-address-controls">
            <button type="button" aria-expanded={cc} aria-controls="compose-cc-field" onClick={() => setCc(!cc)}>CC</button>
            <button type="button" aria-expanded={bcc} aria-controls="compose-bcc-field" onClick={() => setBcc(!bcc)}>BCC</button>
          </div>
        </div>
        <div id="compose-cc-field" className="compose-field" hidden={!cc}>
          <label htmlFor="compose-cc">CC</label>
          <RecipientInput inputRef={ccField} id="compose-cc" initial={seed.cc} contacts={contacts}
            disabled={!cc} onCommit={commitRecipients} {...recipientInputProps("cc")} />
        </div>
        <div id="compose-bcc-field" className="compose-field" hidden={!bcc}>
          <label htmlFor="compose-bcc">BCC</label>
          <RecipientInput inputRef={bccField} id="compose-bcc" initial={seed.bcc} contacts={contacts}
            disabled={!bcc} onCommit={commitRecipients} {...recipientInputProps("bcc")} />
        </div>
        <div className="compose-field">
          <label htmlFor="compose-subject">Subject</label>
          <input ref={subjectField} id="compose-subject" type="text" defaultValue={seed.subject} />
        </div>
        <div className="compose-editor" ref={editor} role="textbox" aria-label="Message"
          aria-multiline="true" aria-describedby={smart.suggesting ? "compose-suggestion-hint" : undefined}
          contentEditable suppressContentEditableWarning data-placeholder="Write your message…"
          onBlur={() => {
            const currentSelection = window.getSelection();
            if (currentSelection?.rangeCount && editor.current?.contains(currentSelection.anchorNode)) {
              selection.current = currentSelection.getRangeAt(0).cloneRange();
            }
          }}
          onPaste={pastePlainText}
          onDrop={(event) => event.preventDefault()} />
        <p id="compose-suggestion-hint" hidden>Suggestions appear as you type. Press Tab to accept.</p>
        <div className="format-toolbar" role="group" aria-label="Message formatting">
          {formatting.map(({ icon, label, command }) => (
            <button key={command} type="button" className="icon-button" aria-label={label} title={label}
              onMouseDown={(event) => {
                event.preventDefault();
                const currentSelection = window.getSelection();
                selection.current = currentSelection?.rangeCount ? currentSelection.getRangeAt(0).cloneRange() : null;
              }}
              onClick={() => format(command)}><Icon name={icon} size={16} /></button>
          ))}
        </div>
        {attachments.length > 0 && <AttachmentList files={attachments} available={available} onRemove={attachmentBusy ? undefined : (id) => {
          files.current = files.current.filter((file) => file.id !== id);
          setAttachments(files.current);
          setAvailable((current) => {
            const remaining = new Map(current);
            remaining.delete(id);
            return remaining;
          });
          scheduleSave();
        }} />}
        <p className="compose-status" role="status" hidden={saveState === "idle" && !attachmentBusy && !checkingAttachments}
          data-tone={attachmentBusy || saveState === "pending" || checkingAttachments ? undefined :
            saveState === "conflict" || saveState === "unsaved" || unstoredAttachments.length ? "warning" :
              saveState === "saved" ? "success" : undefined}>
          {attachmentBusy ? "Saving attachments…" : saveState === "pending" ? "Saving draft…" :
            saveState === "conflict" ? "This draft changed in another tab. Save a copy to keep these edits." :
            saveState === "unsaved" ? "Draft not saved. Your changes are unsaved in browser storage." :
            checkingAttachments ? "Checking draft attachments…" :
            saveState === "saved" && (unstoredAttachments.length
              ? `Draft partially saved — ${unstoredAttachments.length} ${unstoredAttachments.length === 1 ? "attachment" : "attachments"} not stored.`
              : "Draft saved.")}
        </p>
        {retryableAttachments.length > 0 && <button type="button" className="secondary-button" disabled={attachmentBusy || confirmDiscard}
          onClick={() => void retryAttachments()}>Retry attachments</button>}
        {saveState === "conflict" && <button type="button" className="secondary-button"
          disabled={attachmentBusy || confirmDiscard || checkingAttachments}
          onClick={() => void saveCopy()}>Save as new draft</button>}
        {saveState === "unsaved" && <button type="button" className="secondary-button" onClick={() => flush()}>Retry draft save</button>}
        <p id="compose-offline" className="compose-status" data-tone="warning" hidden={online}>
          Sending is unavailable while offline. No email was delivered.
        </p>
        <p id="compose-notice" className="compose-status" role={recipientError ? "alert" : "status"}
          data-tone={recipientError ? "danger" : "warning"} hidden={!recipientError && !status}>{recipientError || status}</p>
        {sendFailed && <p className="compose-status" role="alert" data-tone="danger">Could not save to demo Sent. Your draft is still open.</p>}
        {confirmDiscard && <div className="compose-confirm" role="group" aria-label="Discard draft confirmation">
          <p>Discard this draft and its edits?</p>
          <button type="button" ref={discardCancel} className="secondary-button" onClick={keepDraft}>Keep draft</button>
          <button type="button" className="primary-button" onClick={() => {
            window.clearTimeout(timer.current);
            dirty.current = false;
            onDiscard();
          }}>Discard draft</button>
        </div>}
        <footer className="compose-footer">
          <button type="submit" className="primary-button" disabled={!online || attachmentBusy || confirmDiscard}
            aria-describedby={online ? undefined : "compose-offline"}>
            <Icon name="send" size={16} /> {sendFailed ? "Retry Send" : "Send"}
          </button>
          <input ref={fileInput} type="file" hidden multiple onChange={(event) => {
            const files = Array.from(event.target.files ?? []);
            void attach(files);
            event.target.value = "";
          }} />
          <button type="button" className="icon-button" aria-label="Attach files" title="Attach files" disabled={attachmentBusy || confirmDiscard}
            onClick={() => fileInput.current?.click()}><Icon name="clip" size={20} /></button>
          <button type="button" ref={discardTrigger} className="icon-button compose-discard" aria-label="Discard message"
            title="Discard message" onClick={discard} disabled={attachmentBusy || confirmDiscard}><Icon name="trash" size={18} /></button>
        </footer>
      </form>
    </dialog>
  );
}
