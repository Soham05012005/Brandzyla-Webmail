import type { Ref } from "react";
import { MessageActions } from "@/components/layout/Header";
import { Icon } from "@/components/ui/Icon";
import { sanitizeMailHtml } from "@/features/mail/drafts";
import { demoAccount } from "@/features/mail/mock-data";
import type { MailLabel, Message, MessageAction } from "@/features/mail/types";
import { ScheduledMessage, type ScheduleActions } from "@/features/scheduled/ScheduledMessage";
import { LabelPills } from "./EmailRow";
import { AttachmentList } from "./AttachmentList";

function RecipeCard() {
  return (
    <section className="recipe-card" aria-label="The Sunday Kitchen digital recipe book">
      <div className="recipe-copy">
        <span className="recipe-wordmark"><Icon name="orders" size={16} /> SUNDAY KITCHEN</span>
        <h3>Good food.<br />Slow Sundays.</h3>
        <p>42 recipes for the meals you look forward to all week.</p>
      </div>
      <div className="recipe-artwork" aria-hidden="true">
        <div className="recipe-sheet">
          <span>RECIPE INDEX</span>
          <i /><i /><i /><i /><i /><i />
        </div>
        <div className="recipe-book">
          <span className="book-author">SUNDAY KITCHEN</span>
          <strong>The<br />Recipe<br />Book</strong>
          <div className="citrus-illustration">
            <i className="citrus-leaf leaf-top" /><i className="citrus-leaf leaf-side" />
            <i className="citrus-fruit fruit-back" /><i className="citrus-fruit fruit-front" />
            <i className="citrus-dot" />
          </div>
          <span className="book-edition">RECIPES FOR EVERY DAY</span>
        </div>
      </div>
    </section>
  );
}

export function EmailReader({ message, labels, headingRef, formatDate, scheduled, onBack, onStar, onAction, onMove }: {
  message: Message;
  labels: MailLabel[];
  headingRef: Ref<HTMLHeadingElement>;
  formatDate: (date: string, includeTime?: boolean) => string;
  scheduled: ScheduleActions;
  onBack: () => void;
  onStar: (id: string) => void;
  onAction: (action: MessageAction, trigger: HTMLButtonElement) => void;
  onMove?: (trigger: HTMLButtonElement) => void;
}) {
  return (
    <article className="reader-panel" aria-labelledby="message-title" key={message.id}>
      <div className="reader-mobile-toolbar">
        <button type="button" className="icon-button" onClick={onBack} aria-label="Back to messages">
          <Icon name="back" />
        </button>
        <MessageActions archived={message.archived} folder={message.folder} onAction={onAction} />
      </div>
      <div className="reader-inner">
        <header className="reader-heading">
          <h2 id="message-title" ref={headingRef} tabIndex={-1}>{message.subject || "(No subject)"}</h2>
          <button type="button" className="icon-button reader-close" title="Close email" aria-label="Close email" onClick={onBack}>
            <Icon name="close" />
          </button>
          <LabelPills ids={message.labels} labels={labels} />
        </header>
        <div className="reader-sender">
          <span className={`sender-avatar avatar-${message.avatar}`} aria-hidden="true">{message.initials}</span>
          <div className="sender-details">
            <div className="sender-name"><strong>{message.sender}</strong><span title={message.address}>{message.address}</span></div>
            {message.recipients?.length ? <p>To: {message.recipients.join(", ")}</p> : message.address !== demoAccount.email && <p>to me</p>}
            {message.ccRecipients?.length ? <p>CC: {message.ccRecipients.join(", ")}</p> : null}
            {message.bccRecipients?.length ? <p>BCC: {message.bccRecipients.join(", ")}</p> : null}
          </div>
          <time dateTime={message.dateTime + "Z"}>
            {formatDate(message.dateTime, true)}
          </time>
          <button type="button" className="icon-button reader-star" data-starred={Boolean(message.starred)}
            aria-pressed={Boolean(message.starred)} aria-label="Star selected email"
            onClick={() => onStar(message.id)} title={message.starred ? "Unstar" : "Star"}>
            <Icon name="star" size={18} />
          </button>
        </div>
        {message.folder === "Scheduled" && !message.archived && <ScheduledMessage message={message}
          timestamp={formatDate(message.dateTime, true)} actions={scheduled} />}
        <div className="reader-body">
          {message.artwork === "recipe" && <RecipeCard />}
          {message.demoSent && <p className="demo-sent-note">Local demo message. No email was delivered.</p>}
          {message.html && typeof document !== "undefined"
            ? <div className="reader-rich-text" dangerouslySetInnerHTML={{ __html: sanitizeMailHtml(message.html) }} />
            : message.body.map((paragraph, index) => <p key={index}>{paragraph}</p>)}
          {message.signature && <p>Best,<br /><strong>{message.signature}</strong></p>}
          {Boolean(message.files?.length) && <AttachmentList files={message.files ?? []} />}
          {message.attachment && (
            <div className="reader-attachment">
              <span className="attachment-icon"><Icon name="file" size={19} /></span>
              <span><strong>{message.attachment}</strong><small>Demo attachment</small></span>
            </div>
          )}
        </div>
        <div className="reader-reply-actions">
          <button type="button" className="secondary-button" onClick={(event) => onAction("Reply", event.currentTarget)}>
            <Icon name="reply" size={17} /> Reply
          </button>
          <button type="button" className="secondary-button" onClick={(event) => onAction("Forward", event.currentTarget)}>
            <Icon name="forward" size={17} /> Forward
          </button>
          {onMove && <button type="button" className="secondary-button" onClick={(event) => onMove(event.currentTarget)}>
            <Icon name="folder" size={17} /> Move to folder
          </button>}
        </div>
      </div>
    </article>
  );
}
