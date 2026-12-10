import { useEffect, useState } from "react";
import { Icon } from "@/components/ui/Icon";
import { loadAttachment, type StoredAttachment } from "@/features/mail/storage/attachment-storage";
import type { FileReference } from "@/features/mail/types";

function StoredFile({ file }: { file: FileReference }) {
  const { id, size } = file;
  const [attachment, setAttachment] = useState<StoredAttachment>();

  useEffect(() => {
    let active = true;
    void loadAttachment({ id, size }).then((result) => {
      if (active) setAttachment(result);
    });
    return () => { active = false; };
  }, [id, size]);

  return <Attachment file={file} attachment={attachment} />;
}

function Attachment({ file, attachment, onRemove }: {
  file: FileReference;
  attachment: StoredAttachment | undefined;
  onRemove?: (id: string) => void;
}) {
  function download() {
    if (!attachment) return;
    const url = URL.createObjectURL(attachment.data);
    const link = document.createElement("a");
    link.href = url;
    link.download = file.name;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return (
    <li>
      <Icon name="file" size={14} />
      <span className="attachment-description">
        <button type="button" className="attachment-download" onClick={download} disabled={!attachment}>{file.name}</button>
        <small>{file.size.toLocaleString()} bytes · {file.type || "Unknown type"}{attachment === null ? " · File unavailable" :
          attachment?.temporary ? " · Available in this tab only" : ""}</small>
      </span>
      {onRemove && <button type="button" className="icon-button" aria-label={`Remove ${file.name}`}
        onClick={() => onRemove(file.id)}><Icon name="close" size={14} /></button>}
    </li>
  );
}

export function AttachmentList({ files, available, onRemove }: {
  files: FileReference[];
  available?: ReadonlyMap<string, StoredAttachment>;
  onRemove?: (id: string) => void;
}) {
  return <ul className="compose-files attachment-list" aria-label="Attachments">
    {files.map((file) => available
      ? <Attachment key={file.id} file={file} attachment={available.get(file.id)} onRemove={onRemove} />
      : <StoredFile key={file.id} file={file} />)}
  </ul>;
}
