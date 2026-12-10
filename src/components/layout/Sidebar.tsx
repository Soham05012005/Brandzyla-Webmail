import Link from "next/link";
import type { Ref } from "react";
import { Icon, type IconName } from "@/components/ui/Icon";
import { collections } from "@/features/mail/mock-data";
import { mailFolders, type MailFolder, type MailLabel, type MailView } from "@/features/mail/types";

const folderIcons: Record<MailFolder, IconName> = {
  Inbox: "inbox",
  Sent: "send",
  Drafts: "draft",
  Starred: "star",
  Spam: "spam",
  Trash: "trash",
  Scheduled: "clock",
  Archive: "archive",
};

type Props = {
  view: MailView;
  labels: MailLabel[];
  counts: Partial<Record<MailFolder, number>>;
  collapsed: boolean;
  drawerOpen: boolean;
  composeRef: Ref<HTMLButtonElement>;
  onToggle: () => void;
  onCloseDrawer: () => void;
  onNavigate: (view: MailView) => void;
  onCompose: (trigger: HTMLButtonElement) => void;
  onAddLabel: (trigger: HTMLButtonElement) => void;
  onWorkspaceNavigate: () => boolean;
};

export function Sidebar({
  view, labels, counts, collapsed, drawerOpen, composeRef,
  onToggle, onCloseDrawer, onNavigate, onCompose, onAddLabel, onWorkspaceNavigate,
}: Props) {
  return (
    <aside id="mail-navigation" className="mail-sidebar" data-open={drawerOpen}
      aria-label="Mailbox navigation" onKeyDown={(event) => {
        if (event.key === "Escape" && drawerOpen) onCloseDrawer();
      }}>
      <div className="sidebar-brand">
        <span className="brand-mark"><Icon name="logo" size={22} /></span>
        <span className="brand-name">Brandzyla <span>Mail</span></span>
        <button type="button" className="icon-button sidebar-collapse" onClick={onToggle}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"} aria-expanded={!collapsed}
          aria-controls="mail-navigation" title={collapsed ? "Expand sidebar" : "Collapse sidebar"}>
          <Icon name="collapse" size={17} />
        </button>
        <button type="button" className="icon-button sidebar-dismiss" onClick={onCloseDrawer}
          aria-label="Close mailbox menu" title="Close mailbox menu">
          <Icon name="close" />
        </button>
      </div>

      <div className="sidebar-scroll">
        <button ref={composeRef} type="button" className="primary-button sidebar-compose"
          onClick={(event) => onCompose(event.currentTarget)} title="Compose">
          <Icon name="compose" size={17} /><span className="sidebar-text">Compose</span>
        </button>

        <nav aria-label="Mail folders" className="sidebar-nav">
          {mailFolders.map((folder) => {
            const active = view.kind === "folder" && view.name === folder;
            const count = counts[folder] ?? 0;
            return (
              <button key={folder} type="button" className="nav-item" data-active={active}
                aria-current={active ? "page" : undefined} title={folder}
                onClick={() => onNavigate({ kind: "folder", name: folder })}>
                <Icon name={folderIcons[folder]} size={17} />
                <span className="sidebar-text">{folder}</span>
                {count > 0 && <span className="nav-count" aria-label={`${count} ${folder === "Inbox" ? "unread" : "messages"}`}>{count}</span>}
              </button>
            );
          })}
        </nav>

        <nav className="sidebar-group" aria-labelledby="workspace-heading">
          <h2 id="workspace-heading" className="sidebar-section-heading">Workspace</h2>
          <Link href="/contacts" className="nav-item" title="Contacts" onNavigate={(event) => {
            if (!onWorkspaceNavigate()) event.preventDefault();
          }}><Icon name="user" size={17} /><span className="sidebar-text">Contacts</span></Link>
        </nav>

        <nav className="sidebar-group" aria-labelledby="folders-heading">
          <h2 id="folders-heading" className="sidebar-section-heading">Folders</h2>
          {collections.map((name) => {
            const active = view.kind === "collection" && view.name === name;
            return (
              <button key={name} type="button" className="nav-item" data-active={active}
                aria-current={active ? "page" : undefined} title={name}
                onClick={() => onNavigate({ kind: "collection", name })}>
                <Icon name="folder" size={17} /><span className="sidebar-text">{name}</span>
              </button>
            );
          })}
        </nav>

        <nav className="sidebar-group" aria-labelledby="labels-heading">
          <div className="sidebar-section-toolbar">
            <h2 id="labels-heading" className="sidebar-section-heading">Labels</h2>
            <button type="button" className="icon-button add-label-button" onClick={(event) => onAddLabel(event.currentTarget)}
              aria-label="Add label" title="Add label">
              <Icon name="plus" size={15} />
            </button>
          </div>
          {labels.map((label) => {
            const active = view.kind === "label" && view.id === label.id;
            return (
              <button key={label.id} type="button" className="nav-item" data-active={active}
                aria-current={active ? "page" : undefined} title={label.name}
                onClick={() => onNavigate({ kind: "label", id: label.id })}>
                <span className={`label-icon label-${label.color}`}><Icon name="label" size={15} /></span>
                <span className="sidebar-text">{label.name}</span>
              </button>
            );
          })}
        </nav>
      </div>
      <div className="sidebar-footer"><span className="workspace-dot" /> <span className="sidebar-text">Demo workspace</span></div>
    </aside>
  );
}
