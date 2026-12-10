import { memo } from "react";
import { Icon } from "@/components/ui/Icon";
import type { MailLabel, Message } from "@/features/mail/types";

export function LabelPills({ ids, labels }: { ids: string[]; labels: MailLabel[] }) {
  const assigned = labels.filter(({ id }) => ids.includes(id));
  if (assigned.length === 0) return null;

  return (
    <span className="label-pills">
      {assigned.map((label) => (
        <span key={label.id} className={`label-pill label-${label.color}`}>{label.name}</span>
      ))}
    </span>
  );
}

export const EmailRow = memo(function EmailRow({ message, labels, selected, formatDate }: {
  message: Message;
  labels: MailLabel[];
  selected: boolean;
  formatDate?: (date: string, includeTime?: boolean) => string;
}) {
  return (
    <li className="email-row" data-message-id={message.id} data-selected={selected} data-unread={Boolean(message.unread)}>
      <button type="button" className="email-open" data-mail-action="open" aria-current={selected ? "true" : undefined}>
        <span className="email-meta">
          <span className="email-sender">
            {message.unread && <><span className="unread-dot" aria-hidden="true" /><span className="sr-only">Unread, </span></>}
            <span className="truncate">{message.draft?.to ? `To: ${message.draft.to}` :
              (message.folder === "Drafts" || message.folder === "Scheduled") && message.recipients?.length
                ? `To: ${message.recipients.join(", ")}` : message.sender}</span>
          </span>
          <span className="email-time">
            {(message.attachment || Boolean(message.files?.length)) && <span aria-label="Attachment" role="img"><Icon name="clip" size={13} /></span>}
            <time dateTime={message.dateTime + "Z"}>{formatDate?.(message.dateTime, message.folder === "Scheduled") ?? message.time}</time>
          </span>
        </span>
        <span className="email-subject truncate">{message.subject || (message.folder === "Drafts" ? "Untitled draft" : "(No subject)")}</span>
        <span className="email-preview">{message.preview}</span>
        {message.folder === "Scheduled" && <span className="demo-chip">Demo scheduled</span>}
        <LabelPills ids={message.labels} labels={labels} />
      </button>
      <button type="button" className="icon-button email-star" data-starred={Boolean(message.starred)}
        aria-label={`Star ${message.subject}`} aria-pressed={Boolean(message.starred)} title={message.starred ? "Unstar" : "Star"}
        data-mail-action="star">
        <Icon name="star" size={17} />
      </button>
    </li>
  );
});
