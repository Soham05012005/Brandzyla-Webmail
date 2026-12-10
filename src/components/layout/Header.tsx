import type { Ref } from "react";
import { Icon, type IconName } from "@/components/ui/Icon";
import { AccountMenu } from "@/features/auth/components/AccountMenu";
import type { MessageAction, MessageFolder } from "@/features/mail/types";

const actions: { title: MessageAction; icon: IconName }[] = [
  { title: "Reply", icon: "reply" },
  { title: "Forward", icon: "forward" },
  { title: "Spam", icon: "spam" },
  { title: "Label", icon: "label" },
  { title: "Delete", icon: "trash" },
  { title: "Archive", icon: "archive" },
  { title: "Unread", icon: "inbox" },
];

export function MessageActions({ disabled = false, archived = false, folder, onAction }: {
  disabled?: boolean;
  archived?: boolean;
  folder?: MessageFolder;
  onAction: (action: MessageAction, trigger: HTMLButtonElement) => void;
}) {
  return (
    <div className="message-actions" role="group" aria-label="Email actions">
      {actions.map(({ title, icon }) => {
        const isRestore = archived ? title === "Archive" : title === folder || (title === "Delete" && folder === "Trash");
        const action = isRestore ? "Restore" : title;
        return (
          <button key={title} type="button" className="message-action" data-primary={action === "Reply"}
            onClick={(event) => onAction(action, event.currentTarget)} disabled={disabled}
            title={action === "Unread" ? "Mark as unread" : action} aria-label={action === "Unread" ? "Mark as unread" : action}>
            <Icon name={icon} size={16} /><span>{action}</span>
          </button>
        );
      })}
    </div>
  );
}

type Props = {
  query: string;
  searchRef: Ref<HTMLInputElement>;
  menuRef: Ref<HTMLButtonElement>;
  drawerOpen: boolean;
  messageSelected: boolean;
  messageArchived?: boolean;
  messageFolder?: MessageFolder;
  email: string;
  displayName: string;
  initials: string;
  onNavigate: () => boolean;
  onLogout: () => Promise<void>;
  onSearch: (query: string) => void;
  onMenu: () => void;
  onCompose: (trigger: HTMLButtonElement) => void;
  onAction: (action: MessageAction, trigger: HTMLButtonElement) => void;
};

export function Header({
  query, searchRef, menuRef, drawerOpen, messageSelected, messageArchived, messageFolder, email, onLogout,
  displayName, initials, onNavigate, onSearch, onMenu, onCompose, onAction,
}: Props) {
  return (
    <header className="mail-header">
      <button ref={menuRef} type="button" className="icon-button mobile-menu" onClick={onMenu}
        aria-label="Open mailbox menu" aria-controls="mail-navigation" aria-expanded={drawerOpen}>
        <Icon name="menu" size={20} />
      </button>
      <div className="search-wrap">
        <div className="search-box" role="search">
          <Icon name="search" size={18} />
          <input ref={searchRef} type="search" aria-label="Search emails" placeholder="Search emails"
            value={query} onChange={(event) => onSearch(event.target.value)} />
          {query && (
            <button type="button" className="icon-button search-clear" aria-label="Clear search"
              onClick={() => onSearch("")}><Icon name="close" size={15} /></button>
          )}
        </div>
      </div>
      <div className="header-context">
        <MessageActions disabled={!messageSelected} archived={messageArchived} folder={messageFolder} onAction={onAction} />
      </div>
      <button type="button" className="icon-button mobile-compose" aria-label="Compose"
        onClick={(event) => onCompose(event.currentTarget)}><Icon name="compose" size={19} /></button>
      <AccountMenu email={email} name={displayName} initials={initials} onLogout={onLogout} onNavigate={onNavigate} />
    </header>
  );
}
