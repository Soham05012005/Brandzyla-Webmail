"use client";

import dynamic from "next/dynamic";
import { useEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import type { ComposeControls, ComposeMode, SaveResult } from "@/components/mail/ComposeWindow";
import { EmailList } from "@/components/mail/EmailList";
import { EmailReader } from "@/components/mail/EmailReader";
import { FolderDialog, type FolderDialogMode } from "@/components/mail/FolderDialog";
import { LabelDialog } from "@/components/mail/LabelDialog";
import { Icon } from "@/components/ui/Icon";
import { contactsRecord } from "@/features/contacts/storage";
import { composedMessage, draftSeed, meaningful, newMailId, recipients } from "@/features/mail/drafts";
import { applyFolderOperation, canFileMessage, type FolderOperation } from "@/features/mail/folders";
import { demoAccount } from "@/features/mail/mock-data";
import { loadMailbox, mailboxStorageKey } from "@/features/mail/storage/mailbox-storage";
import { mailFolders, type ComposeContent, type ComposeSeed, type MailLabel, type MailView, type Message, type MessageAction, type MessageFolder } from "@/features/mail/types";
import { useMailbox } from "@/features/mail/useMailbox";
import { createMailDateFormatter, preferencesRecord, profileInitials, type EmailFilter } from "@/features/preferences/model";
import { useLocalRecord } from "@/features/preferences/useLocalRecord";
import { ConnectivityNotice } from "@/features/pwa/PwaRuntime";
import type { ScheduleActions, ScheduleUpdate } from "@/features/scheduled/ScheduledMessage";
import { Header } from "./Header";
import { PanelDivider } from "./PanelDivider";
import { Sidebar } from "./Sidebar";
import { usePanelLayout } from "./usePanelLayout";

const ComposeWindow = dynamic(() => import("@/components/mail/ComposeWindow").then((module) => module.ComposeWindow));
const mobileBreakpoint = "(max-width: 767px)";
const moveTargets = { Spam: "Spam", Delete: "Trash" } as const;
const initialComposeMode: ComposeMode = { size: "normal", minimized: false };
const searchText = new WeakMap<Message, string>();
type MailStatus = { text: string; tone: "success" | "info" | "warning" };

function belongsToView(message: Message, view: MailView) {
  const folder = message.archived ? "Archive" : message.folder;
  const customId = canFileMessage(message) ? message.customFolderId : undefined;
  if (view.kind === "folder") {
    return view.name === "Starred"
      ? message.starred && folder !== "Trash" && folder !== "Spam"
      : !customId && folder === view.name;
  }
  if (folder === "Trash" || folder === "Spam") return false;
  if (view.kind === "custom") return customId === view.id;
  return view.kind === "collection" ? !customId && message.collection === view.name : message.labels.includes(view.id);
}

function matchesFilter(message: Message, filter: EmailFilter) {
  if (filter === "unread") return message.unread;
  if (filter === "starred") return message.starred;
  if (filter === "attachments") return message.attachment || message.files?.length;
  return true;
}

function matchesSearch(message: Message, term: string) {
  const cached = searchText.get(message);
  if (cached !== undefined) return cached.includes(term);

  const { sender, address, subject, preview, body, recipients, ccRecipients, bccRecipients, draft, attachment, files } = message;
  const text = [
    sender, address, subject, preview, ...body,
    ...(recipients ?? []), ...(ccRecipients ?? []), ...(bccRecipients ?? []), draft?.to, draft?.cc, draft?.bcc,
    attachment, ...(files?.map(({ name }) => name) ?? []),
  ].join(" ").toLowerCase();
  searchText.set(message, text);
  return text.includes(term);
}

function draftRevision(message: Message | undefined): string | undefined {
  return message && JSON.stringify([message.folder, message.archived, draftSeed(message)]);
}

export function MailLayout({ email, onLogout }: { email: string; onLogout: () => Promise<void> }) {
  const { mailbox: { messages, labels, folders }, change, live, notice, dirty } = useMailbox(email);
  const { value: preferences } = useLocalRecord(preferencesRecord(email));
  const { value: contacts } = useLocalRecord(contactsRecord(email));
  const { filter: defaultFilter, dateFormat, timeFormat } = preferences;
  const [view, setView] = useState<MailView>({ kind: "folder", name: "Inbox" });
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [filterOverride, setFilter] = useState<EmailFilter | null>(null);
  const [openedSearchResults, setOpenedSearchResults] = useState<string[]>([]);
  const [collapsed, setCollapsed] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [compose, setCompose] = useState<{
    id: string; seed: ComposeSeed; existing: boolean; signatureOnly?: string; initialSaveResult: Exclude<SaveResult, "conflict">;
  } | null>(null);
  const [composeMode, setComposeMode] = useState(initialComposeMode);
  const [labelDialog, setLabelDialog] = useState<{ messageId: string | null } | null>(null);
  const [folderDialog, setFolderDialog] = useState<FolderDialogMode | null>(null);
  const [status, setStatus] = useState<MailStatus | null>(null);

  const searchRef = useRef<HTMLInputElement>(null);
  const composeButton = useRef<HTMLButtonElement>(null);
  const menuButton = useRef<HTMLButtonElement>(null);
  const readerHeading = useRef<HTMLHeadingElement>(null);
  const composeOrigin = useRef<HTMLButtonElement | null>(null);
  const labelOrigin = useRef<HTMLButtonElement | null>(null);
  const folderOrigin = useRef<HTMLButtonElement | null>(null);
  const focusDrawerCompose = useRef(false);
  const composeControls = useRef<ComposeControls>(null);
  const expectedDraft = useRef<string | undefined>(undefined);
  const listScroll = useRef(0);
  const listScrollRef = useRef<HTMLDivElement>(null);
  const selectionOrigin = useRef<HTMLButtonElement | null>(null);

  const activeCustomFolder = view.kind === "custom" ? folders.find(({ id }) => id === view.id) : undefined;
  if (view.kind === "custom" && !activeCustomFolder) {
    setView({ kind: "folder", name: "Inbox" });
    setSelectedId(null);
    setFilter(null);
    setQuery("");
    setOpenedSearchResults([]);
  }
  const counts = useMemo(() => Object.fromEntries(mailFolders.map((name) => [
    name, messages.filter((message) => belongsToView(message, { kind: "folder", name }) && (name !== "Inbox" || message.unread)).length,
  ])), [messages]);
  const folderCounts = useMemo(() => {
    const counts = new Map<string, number>();
    for (const message of messages) {
      if (message.customFolderId && canFileMessage(message)) {
        const id = message.customFolderId;
        counts.set(id, (counts.get(id) ?? 0) + 1);
      }
    }
    return counts;
  }, [messages]);
  const { scopedMessages, unread } = useMemo(() => {
    const scopedMessages = messages.filter((message) => belongsToView(message, view));
    return { scopedMessages, unread: scopedMessages.filter((message) => message.unread).length };
  }, [messages, view]);
  const filter = filterOverride ?? (view.kind === "folder" && view.name === "Inbox" ? defaultFilter : "all");
  const term = query.trim().toLowerCase();
  const searchMatches = useMemo(() => term ? scopedMessages.filter((message) => matchesSearch(message, term)) : scopedMessages, [scopedMessages, term]);
  const visibleMessages = useMemo(() => filter === "all" ? searchMatches : searchMatches.filter((message) => (
    matchesFilter(message, filter) ||
    (term && filter === "unread" && openedSearchResults.includes(message.id))
  )), [searchMatches, filter, term, openedSearchResults]);
  const selected = selectedId ? searchMatches.find((message) => message.id === selectedId) : undefined;
  // Clear selection when search or a mailbox update removes the selected message.
  if (selectedId && !selected) setSelectedId(null);
  const panels = usePanelLayout(email, collapsed, Boolean(selected));
  const title = view.kind === "label" ? labels.find((label) => label.id === view.id)?.name ?? "Label"
    : view.kind === "custom" ? activeCustomFolder?.name ?? "Inbox" : view.name;
  const labelMessage = labelDialog?.messageId ? messages.find((message) => message.id === labelDialog.messageId) : undefined;
  const listOnly = !selected;
  const formatDate = useMemo(() => createMailDateFormatter(dateFormat, timeFormat), [dateFormat, timeFormat]);

  useEffect(() => {
    const mobile = window.matchMedia(mobileBreakpoint);
    const closeOnDesktop = (event: MediaQueryListEvent) => {
      if (event.matches || !drawerOpen) return;
      const focused = document.activeElement;
      setDrawerOpen(false);
      if (focused === document.body || focused?.classList.contains("sidebar-dismiss")) {
        requestAnimationFrame(() => {
          if (!mobile.matches && (document.activeElement === document.body || document.activeElement === focused)) {
            composeButton.current?.focus({ preventScroll: true });
          }
        });
      }
    };
    mobile.addEventListener("change", closeOnDesktop);
    return () => mobile.removeEventListener("change", closeOnDesktop);
  }, [drawerOpen]);

  useEffect(() => {
    if (!drawerOpen) return;
    if (focusDrawerCompose.current) {
      focusDrawerCompose.current = false;
      composeButton.current?.focus();
    } else {
      document.querySelector<HTMLButtonElement>(".sidebar-dismiss")?.focus();
    }
  }, [drawerOpen]);

  useEffect(() => {
    if (selectedId && window.matchMedia(mobileBreakpoint).matches) readerHeading.current?.focus();
  }, [selectedId]);

  useEffect(() => {
    if (!status) return;
    const timeout = window.setTimeout(() => setStatus(null), 4200);
    return () => window.clearTimeout(timeout);
  }, [status]);

  function showStatus(text: string, tone: MailStatus["tone"] = "success") {
    setStatus({ text, tone });
  }

  function updateMessage(id: string, update: (message: Message) => Message) {
    return change((current) => ({ ...current, messages: current.messages.map((message) => message.id === id ? update(message) : message) }));
  }

  function closeDrawer() {
    setDrawerOpen(false);
    requestAnimationFrame(() => menuButton.current?.focus());
  }

  function navigate(next: MailView) {
    setView(next);
    setSelectedId(null);
    setFilter(null);
    setQuery("");
    setOpenedSearchResults([]);
    if (drawerOpen) closeDrawer();
  }

  function selectMessage(id: string, trigger: HTMLButtonElement) {
    const message = messages.find((entry) => entry.id === id);
    if (message?.folder === "Drafts" && !message.archived) {
      if (compose?.id === id) {
        openCompose(trigger);
        return;
      }
      if (composeControls.current?.attaching() || composeControls.current?.flush() === "conflict") return;
      showComposer(trigger, id, draftSeed(message), message);
      return;
    }
    listScroll.current = listScrollRef.current?.scrollTop ?? 0;
    selectionOrigin.current = trigger;
    setSelectedId(id);
    if (term && filter === "unread") {
      // Opening a result updates its read state without changing this search.
      setOpenedSearchResults((current) => current.includes(id) ? current : [...current, id]);
    }
    if (message?.unread) updateMessage(id, (current) => ({ ...current, unread: false }));
  }

  function toggleStar(id: string) {
    updateMessage(id, (message) => ({ ...message, starred: !message.starred }));
  }

  function backToList() {
    const row = selectionOrigin.current;
    const mobile = window.matchMedia(mobileBreakpoint).matches;
    selectionOrigin.current = null;
    setSelectedId(null);
    requestAnimationFrame(() => {
      if (selectionOrigin.current) return;
      (row?.getClientRects().length ? row : searchRef.current)?.focus({ preventScroll: true });
      if (mobile && listScrollRef.current) listScrollRef.current.scrollTop = listScroll.current;
    });
  }

  function openCompose(trigger: HTMLButtonElement, seed: ComposeSeed = {}) {
    composeOrigin.current = trigger;
    setDrawerOpen(false);
    if (compose) {
      if (composeMode.minimized) setComposeMode({ ...composeMode, minimized: false });
      requestAnimationFrame(() => document.getElementById("compose-to")?.focus());
      return;
    }
    const signature = preferences.signatureEnabled && preferences.signature ? preferences.signature : "";
    const body = signature ? (seed.body ? `${seed.body}\n\n${signature}` : `\n\n${signature}`) : seed.body;
    const signatureOnly = signature && !meaningful({ to: seed.to ?? "", cc: seed.cc ?? "", bcc: seed.bcc ?? "",
      subject: seed.subject ?? "", body: seed.body ?? "", html: seed.html ?? "", files: seed.files ?? [] })
      ? signature : undefined;
    showComposer(trigger, newMailId("draft"), { ...seed, body }, undefined, signatureOnly);
  }

  function showComposer(trigger: HTMLButtonElement, id: string, seed: ComposeSeed, message?: Message, signatureOnly?: string) {
    composeOrigin.current = trigger;
    setDrawerOpen(false);
    expectedDraft.current = draftRevision(message);
    setComposeMode(initialComposeMode);
    let initialSaveResult: Exclude<SaveResult, "conflict"> = "idle";
    if (message) {
      const snapshot = live.current;
      if (snapshot.dirty) {
        const stored = loadMailbox(mailboxStorageKey(email));
        const savedDraft = stored.writable && stored.raw
          ? stored.mailbox.messages.find((entry) => entry.id === id)
          : undefined;
        initialSaveResult = draftRevision(savedDraft) === expectedDraft.current ? "saved" : "unsaved";
      } else if (snapshot.writable && snapshot.raw) {
        initialSaveResult = "saved";
      }
    }
    setCompose({ id, seed, existing: Boolean(message), initialSaveResult, signatureOnly });
  }

  function saveDraft(content: ComposeContent): SaveResult {
    if (!compose) return "conflict";
    const previous = live.current.mailbox.messages.find(({ id }) => id === compose.id);
    if (draftRevision(previous) !== expectedDraft.current) return "conflict";
    const body = compose.signatureOnly && content.body.trim() === compose.signatureOnly ? "" : content.body;
    if (!previous && !meaningful({ ...content, body })) return "idle";

    const message = composedMessage(compose.id, email, content, previous);
    const unchanged = draftRevision(message) === draftRevision(previous);
    const saved = change((current) => unchanged ? current : ({
      ...current, messages: [message, ...current.messages.filter(({ id }) => id !== message.id)],
    }));
    expectedDraft.current = draftRevision(message);
    return saved ? "saved" : "unsaved";
  }

  function sendDraft(content: ComposeContent): SaveResult {
    if (!compose) return "conflict";
    const previous = live.current.mailbox.messages.find(({ id }) => id === compose.id);
    if (draftRevision(previous) !== expectedDraft.current) return "conflict";
    const sent: Message = {
      ...composedMessage(compose.id, email, content, previous),
      folder: "Sent",
      draft: undefined,
      demoSent: true,
      recipients: recipients(content.to),
      ccRecipients: recipients(content.cc),
      bccRecipients: recipients(content.bcc),
    };
    const saved = change((current) => ({
      ...current, messages: [sent, ...current.messages.filter(({ id }) => id !== sent.id)],
    }), { requirePersistence: true });
    if (!saved) return "unsaved";
    showStatus("Added to demo Sent folder. No email was delivered.");
    closeCompose();
    return "saved";
  }

  function discardDraft() {
    if (!compose) return;
    const previous = live.current.mailbox.messages.find(({ id }) => id === compose.id);
    if (previous && draftRevision(previous) === expectedDraft.current) {
      const saved = change((current) => ({ ...current, messages: current.messages.filter(({ id }) => id !== compose.id) }));
      showStatus(saved ? "Draft discarded." : "Draft removed from this view. The saved copy may still exist.", saved ? "success" : "warning");
    }
    closeCompose();
  }

  function saveDraftCopy(content: ComposeContent) {
    const id = newMailId("draft");
    const message = composedMessage(id, email, content);
    const saved = change((current) => ({ ...current, messages: [message, ...current.messages] }));
    expectedDraft.current = draftRevision(message);
    setCompose({ id, seed: content, existing: true, initialSaveResult: saved ? "saved" : "unsaved" });
    showStatus(saved ? "Saved a new draft." : "Draft copy is open but browser storage could not save it.", saved ? "success" : "warning");
  }

  function closeCompose() {
    const origin = composeOrigin.current;
    setCompose(null);
    if (origin === composeButton.current && window.matchMedia(mobileBreakpoint).matches) {
      focusDrawerCompose.current = true;
      setDrawerOpen(true);
      return;
    }
    requestAnimationFrame(() => {
      origin?.focus();
      if (document.activeElement === origin) return;
      if (menuButton.current?.getClientRects().length) menuButton.current.focus();
      else composeButton.current?.focus();
    });
  }

  function moveMessage(message: Message, folder: MessageFolder, archived = false, restoreHistory = message.restoreHistory) {
    if (message.folder === folder && Boolean(message.archived) === archived) {
      showStatus(`Email is already in ${folder}.`, "info");
      return;
    }
    const scheduled = message.folder === "Scheduled" || folder === "Scheduled";
    const saved = change((current) => ({ ...current, messages: current.messages.map((entry) => entry.id === message.id
      ? { ...entry, folder, archived, restoreHistory, unread: false } : entry),
    }), { requirePersistence: scheduled });
    if (scheduled && !saved) {
      showStatus("Couldn’t save the scheduled message change. Try again.", "warning");
      return;
    }
    backToList();
    const restored = message.archived && !archived || (message.restoreHistory?.length ?? 0) > (restoreHistory?.length ?? 0);
    showStatus(saved ? (archived ? "Email archived." : `Email ${restored ? "restored" : "moved"} to ${folder}.`)
      : "Folder updated in this tab. Browser storage hasn’t saved the move.", saved ? "success" : "warning");
  }

  function onAction(action: MessageAction, trigger: HTMLButtonElement) {
    if (!selected) return;
    if (action === "Unread") {
      const saved = updateMessage(selected.id, (message) => ({ ...message, unread: true }));
      showStatus(saved ? "Marked as unread." : "Marked as unread in this tab. Browser storage hasn’t saved the change.", saved ? "success" : "warning");
      return;
    }
    if (action === "Label") {
      labelOrigin.current = trigger;
      setLabelDialog({ messageId: selected.id });
      return;
    }
    if (action === "Reply" || action === "Forward") {
      if (compose) {
        openCompose(trigger);
        showStatus("Close the current message to start another.", "info");
        return;
      }
      const prefix = action === "Reply" ? "Re:" : "Fwd:";
      const replyTo = selected.address === demoAccount.email || selected.address.toLowerCase() === email.toLowerCase()
        ? selected.recipients?.join(", ")
        : selected.address;
      openCompose(trigger, {
        to: action === "Reply" ? replyTo : undefined,
        subject: selected.subject.toLowerCase().startsWith(prefix.toLowerCase())
          ? selected.subject : `${prefix} ${selected.subject}`,
        body: action === "Forward" ? `\n\nForwarded from ${selected.sender}\n\n${selected.body.join("\n\n")}` : undefined,
      });
      return;
    }
    if (action === "Archive" || (action === "Restore" && selected.archived)) {
      moveMessage(selected, selected.folder, action === "Archive");
      return;
    }
    if (action === "Restore") {
      const history = selected.restoreHistory ?? [];
      const destination = history.at(-1) ?? { folder: "Inbox", archived: false };
      moveMessage(selected, destination.folder, destination.archived, history.slice(0, -1));
      return;
    }
    const folder = moveTargets[action];
    const history = selected.restoreHistory ?? [];
    const previousIndex = history.findIndex((entry) => entry.folder === folder && !entry.archived);
    moveMessage(selected, folder, false, previousIndex < 0
      ? [...history, { folder: selected.folder, archived: Boolean(selected.archived) }]
      : history.slice(0, previousIndex));
  }

  function saveSchedule(id: string, update: ScheduleUpdate) {
    const current = live.current.mailbox.messages.find((message) => message.id === id);
    if (current?.folder !== "Scheduled" || current.archived) return false;
    const saved = change((mailbox) => ({ ...mailbox, messages: mailbox.messages.map((message) =>
      message.id === id ? { ...message, ...update, html: update.body ? undefined : message.html } : message,
    ) }), { requirePersistence: true });
    if (saved) showStatus("Demo schedule updated.");
    return saved;
  }

  function moveScheduled(id: string, action: "cancel" | "delete") {
    const current = live.current.mailbox.messages.find((message) => message.id === id);
    if (current?.folder !== "Scheduled" || current.archived) return false;
    const next: Message = action === "delete" ? {
      ...current, folder: "Trash", restoreHistory: [...(current.restoreHistory ?? []), { folder: "Scheduled", archived: false }],
    } : {
      ...current, folder: "Drafts", unread: false, restoreHistory: undefined,
      body: current.signature ? [...current.body, "", "Best,", current.signature] : current.body,
      signature: undefined,
      draft: { createdAt: current.dateTime, to: current.recipients?.join(", ") ?? "",
        cc: current.ccRecipients?.join(", ") ?? "", bcc: current.bccRecipients?.join(", ") ?? "" },
    };
    const saved = change((mailbox) => ({ ...mailbox, messages: mailbox.messages.map((message) =>
      message.id === id ? next : message,
    ) }), { requirePersistence: true });
    if (!saved) return false;
    backToList();
    showStatus(action === "cancel" ? "Schedule canceled. Message moved to Drafts." : "Scheduled message moved to Trash.");
    return true;
  }

  const scheduleActions: ScheduleActions = { save: saveSchedule, move: moveScheduled };

  function canLeaveMailbox() {
    if (composeControls.current?.attaching()) {
      showStatus("Wait for attachment saving before leaving the mailbox.", "info");
      return false;
    }
    const draft = composeControls.current?.flush();
    return !(live.current.dirty || draft === "conflict") ||
      window.confirm("Some mailbox changes are unsaved. Leave the mailbox?");
  }

  function closeLabels() {
    setLabelDialog(null);
    requestAnimationFrame(() => labelOrigin.current?.focus());
  }

  function openFolderDialog(mode: FolderDialogMode, trigger: HTMLButtonElement) {
    folderOrigin.current = trigger;
    setFolderDialog(mode);
  }

  function closeFolderDialog(operation?: FolderOperation) {
    setFolderDialog(null);
    if (operation?.kind === "move") {
      backToList();
      return;
    }
    const origin = folderOrigin.current;
    requestAnimationFrame(() => {
      origin?.focus();
      if (document.activeElement === origin) return;
      const drawerClosed = window.matchMedia(mobileBreakpoint).matches && !drawerOpen;
      (drawerClosed ? menuButton.current : document.getElementById("create-folder"))?.focus();
    });
  }

  function submitFolderOperation(operation: FolderOperation) {
    const next = applyFolderOperation(live.current.mailbox, operation);
    if (typeof next === "string") return { message: next };
    let issue = "";
    const saved = change(() => next, { requirePersistence: true, onFailure: (notice) => { issue = notice; } });
    if (!saved) {
      if (issue.startsWith("The saved mailbox changed")) {
        return { message: "Another tab changed the mailbox. Retry saving after it syncs, or reopen the mailbox and try again.", retryable: true };
      }
      return { message: live.current.writable ? "Couldn’t save folder changes to browser storage. Free some space or check storage permissions and try again."
        : issue, retryable: true };
    }
    showStatus(operation.kind === "create" ? "Folder created." : operation.kind === "rename" ? "Folder renamed."
      : operation.kind === "delete" ? "Folder deleted. Its emails were kept." : "Email moved.");
    return null;
  }

  function retryMailboxSave() {
    return change((current) => current);
  }

  function addLabel(name: string, color: MailLabel["color"]) {
    const id = newMailId("label");
    const saved = change((current) => ({ ...current, labels: [...current.labels, { id, name, color }] }));
    closeLabels();
    showStatus(saved ? `Label “${name}” created.` : "Label added in this tab. Browser storage hasn’t saved it.", saved ? "success" : "warning");
  }

  function deleteLabel(id: string) {
    const saved = change((current) => ({
      ...current, labels: current.labels.filter((label) => label.id !== id),
      messages: current.messages.map((message) => message.labels.includes(id)
        ? { ...message, labels: message.labels.filter((labelId) => labelId !== id) }
        : message),
    }));
    if (view.kind === "label" && view.id === id) navigate({ kind: "folder", name: "Inbox" });
    showStatus(saved ? "Label deleted." : "Label removed in this tab. Browser storage hasn’t saved the removal.", saved ? "success" : "warning");
  }

  return (
    <div className="mail-layout" data-collapsed={collapsed} data-density={preferences.density}
      data-previews={preferences.preview} data-resizing={panels.dragging}
      style={{ "--workspace-sidebar": `${panels.sidebar}px`, "--workspace-list": `${panels.list}px` } as CSSProperties}>
      <Sidebar view={view} labels={labels} folders={folders} folderCounts={folderCounts} composeRef={composeButton} collapsed={collapsed}
        drawerOpen={drawerOpen} counts={counts}
        onToggle={() => setCollapsed(!collapsed)} onCloseDrawer={closeDrawer}
        onNavigate={navigate} onCompose={openCompose} onWorkspaceNavigate={canLeaveMailbox}
        onCreateFolder={(trigger) => openFolderDialog({ kind: "create", id: newMailId("folder") }, trigger)}
        onManageFolder={(folder, trigger) => openFolderDialog({ kind: "rename", folder }, trigger)}
        onAddLabel={(trigger) => {
          labelOrigin.current = trigger;
          setLabelDialog({ messageId: null });
        }} />
      {!collapsed && <PanelDivider {...panels.divider("sidebar")} />}
      {drawerOpen && <button type="button" className="sidebar-backdrop" onClick={closeDrawer}
        tabIndex={-1} aria-label="Close mailbox menu" />}
      <div className="mail-content" inert={drawerOpen}>
        <Header query={query} searchRef={searchRef} menuRef={menuButton} drawerOpen={drawerOpen}
          email={email} displayName={preferences.displayName} initials={profileInitials(email, preferences)}
          onNavigate={canLeaveMailbox} onLogout={async () => {
            if (composeControls.current?.attaching()) {
              showStatus("Wait for attachment saving before signing out.", "info");
              return;
            }
            const draft = composeControls.current?.flush();
            if ((live.current.dirty || draft === "conflict") &&
              !window.confirm("Some mailbox changes are unsaved. Sign out and lose these changes?")) return;
            await onLogout();
          }}
          messageFolder={selected?.folder}
          messageSelected={Boolean(selected)} messageArchived={selected?.archived} onSearch={(value) => {
            if (value.trim().toLowerCase() !== term) setOpenedSearchResults([]);
            setQuery(value);
          }} onMenu={() => setDrawerOpen(true)} onCompose={openCompose} onAction={onAction} />
        <ConnectivityNotice />
        {notice && <div className="mail-notice" role="status">
          {notice}
          {dirty && <button type="button" onClick={retryMailboxSave}>Retry saving</button>}
        </div>}
        {panels.issue && <div className="mail-notice" role="status">{panels.issue}</div>}
        <main className="mail-panels" data-mobile-reader={Boolean(selected)} data-list-only={listOnly}>
          <EmailList title={title} messages={visibleMessages} labels={labels} selectedId={selected?.id ?? null}
            unread={unread} total={scopedMessages.length} formatDate={formatDate}
            query={term} filter={filter} scrollRef={listScrollRef} onFilter={(value) => {
              setFilter(value);
              setOpenedSearchResults([]);
              if (value !== filter && selected && !matchesFilter(selected, value)) setSelectedId(null);
            }} onSelect={selectMessage} onStar={toggleStar} />
          {!listOnly && <PanelDivider {...panels.divider("list")} />}
          {selected && <EmailReader message={selected} labels={labels} headingRef={readerHeading}
            formatDate={formatDate} scheduled={scheduleActions} onBack={backToList} onStar={toggleStar} onAction={onAction}
            onMove={folders.length > 0 && canFileMessage(selected)
              ? (trigger) => openFolderDialog({ kind: "move", message: selected }, trigger) : undefined} />}
        </main>
        {compose && <ComposeWindow key={compose.id} seed={compose.seed} existing={compose.existing}
          initialSaveResult={compose.initialSaveResult} controlsRef={composeControls}
          mode={composeMode} from={email} contacts={contacts} signatureOnly={Boolean(compose.signatureOnly)}
          mobileBreakpoint={mobileBreakpoint} otherDialogOpen={Boolean(labelDialog || folderDialog)}
          onMode={setComposeMode} onClose={closeCompose} onSave={saveDraft} onSend={sendDraft} onDiscard={discardDraft}
          onSaveCopy={saveDraftCopy} />}
      </div>
      {labelDialog && (
        <LabelDialog labels={labels} selected={labelMessage?.labels ?? null} storageIssue={dirty ? notice : ""}
          onRetrySave={retryMailboxSave} onClose={closeLabels}
          onCreate={addLabel} onDelete={deleteLabel} onToggle={(id) => {
            if (!labelMessage) return;
            updateMessage(labelMessage.id, (message) => ({
              ...message,
              labels: message.labels.includes(id) ? message.labels.filter((label) => label !== id) : [...message.labels, id],
            }));
          }} />
      )}
      {folderDialog && <FolderDialog mode={folderDialog} folders={folders}
        onClose={closeFolderDialog} onSubmit={submitFolderOperation} />}
      <div className="mail-status" role="status" data-tone={status?.tone} hidden={!status}>
        {status?.tone === "success" && <Icon name="check" size={17} />}
        {status?.tone === "warning" && <Icon name="spam" size={17} />}
        {status?.text}
      </div>
    </div>
  );
}
