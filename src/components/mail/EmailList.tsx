import { useMemo, type Ref } from "react";
import { Icon } from "@/components/ui/Icon";
import type { MailLabel, Message } from "@/features/mail/types";
import { inboxFilters as filterOptions, type EmailFilter } from "@/features/preferences/model";
import { EmailRow } from "./EmailRow";

export function EmailList({
  title, messages, labels, selectedId, unread, total, query, filter, formatDate, scrollRef, onFilter, onSelect, onStar,
}: {
  title: string;
  messages: Message[];
  labels: MailLabel[];
  selectedId: string | null;
  unread: number;
  total: number;
  query: string;
  filter: EmailFilter;
  formatDate?: (date: string, includeTime?: boolean) => string;
  scrollRef: Ref<HTMLDivElement>;
  onFilter: (filter: EmailFilter) => void;
  onSelect: (id: string, trigger: HTMLButtonElement) => void;
  onStar: (id: string) => void;
}) {
  const rows = useMemo(() => messages.map((message) => (
    <EmailRow key={message.id} message={message} labels={labels} selected={message.id === selectedId} formatDate={formatDate} />
  )), [messages, labels, selectedId, formatDate]);

  return (
    <section id="mail-message-list" className="email-list-panel" aria-labelledby="folder-title">
      <div className="list-heading">
        <div className="min-w-0">
          <h1 id="folder-title" className="truncate">{title}</h1>
          <p aria-live="polite">
            {query || filter !== "all" ? `${messages.length} of ${total} messages` :
              `${total} ${total === 1 ? "message" : "messages"}`}
            {unread > 0 && <> <span aria-hidden="true">·</span> {unread} unread</>}
          </p>
        </div>
        <div className="filter-select">
          <select aria-label="Filter messages" value={filter}
            onChange={(event) => {
              const option = filterOptions.find(({ value }) => value === event.currentTarget.value);
              if (option) onFilter(option.value);
              else event.currentTarget.value = filter;
            }}>
            {filterOptions.map(({ value, label }) => <option key={value} value={value}>{label}</option>)}
          </select>
          <Icon name="chevron" size={13} />
        </div>
      </div>
      <div className="list-scroll" ref={scrollRef}>
        {messages.length > 0 ? (
          <ul className="message-list" aria-label={`${title} messages`}
            onClick={(event) => {
              const button = event.target instanceof Element ? event.target.closest<HTMLButtonElement>("button[data-mail-action]") : null;
              const id = button?.closest<HTMLElement>("[data-message-id]")?.dataset.messageId;
              if (!button || !id) return;
              if (button.dataset.mailAction === "open") onSelect(id, button);
              if (button.dataset.mailAction === "star") onStar(id);
            }}>
            {rows}
          </ul>
        ) : (
          <div className="panel-empty">
            <span className="empty-icon"><Icon name={query ? "search" : "inbox"} size={24} /></span>
            <h2>{query || filter !== "all" ? "No matching emails" :
              title === "Drafts" ? "No saved drafts" : title === "Sent" ? "No sent messages" : "This folder is empty"}</h2>
            <p>{query ? "Try another sender, subject, or keyword." : filter !== "all" ? "Try a different message filter." : "Messages in this view will appear here."}</p>
          </div>
        )}
      </div>
    </section>
  );
}
