import { useState } from "react";
import { FormFeedback, WorkspaceCard } from "@/components/ui/WorkspaceForm";

export type SignatureSettings = { signature: string; signatureEnabled: boolean };

export function SignatureForm({ value, save }: { value: SignatureSettings; save: (settings: SignatureSettings) => boolean }) {
  const [text, setText] = useState(value.signature);
  const [enabled, setEnabled] = useState(value.signatureEnabled);
  const [status, setStatus] = useState("");
  const [failed, setFailed] = useState(false);
  const saved = status && text.trim() === value.signature && enabled === value.signatureEnabled ? status : "";

  return <WorkspaceCard title="Email signature" description="Add a plain-text signature to new messages.">
    <form className="workspace-form" onSubmit={(event) => {
      event.preventDefault();
      const committed = save({ signature: text.trim(), signatureEnabled: enabled });
      setFailed(!committed);
      setStatus(committed ? "Signature saved." : "");
    }}>
      <label className="workspace-check"><input type="checkbox" checked={enabled}
        onChange={(event) => { setEnabled(event.target.checked); setStatus(""); }} /> Add signature to new messages</label>
      <label>Signature <textarea value={text} maxLength={2000} rows={4}
        onChange={(event) => { setText(event.target.value); setStatus(""); }} /></label>
      <div className="signature-preview"><strong>Preview</strong><p>{enabled && text.trim() ? text : "No signature will be added."}</p></div>
      <button type="submit" className="primary-button">Save signature</button>
      <FormFeedback issue={failed ? "Couldn’t save the signature. Your edits are still open." : undefined} success={saved} />
    </form>
  </WorkspaceCard>;
}
