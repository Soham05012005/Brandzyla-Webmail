import { isRecord, localRecordChanged } from "./localRecord";

export const themes = ["light", "dark", "system"] as const;
export type Theme = typeof themes[number];

export const inboxFilters = [
  { value: "all", label: "All messages" },
  { value: "unread", label: "Unread" },
  { value: "starred", label: "Starred" },
  { value: "attachments", label: "Attachments" },
] as const;

export type EmailFilter = typeof inboxFilters[number]["value"];
type Preferences = {
  density: "comfortable" | "compact";
  filter: EmailFilter;
  preview: boolean;
  reading: "split" | "list";
  newMail: boolean;
  reminders: boolean;
  sound: boolean;
  desktop: boolean;
  signatureEnabled: boolean;
  signature: string;
  displayName: string;
  initials: string;
  dateFormat: "short" | "numeric";
  timeFormat: "12" | "24";
  smartCompose: boolean;
};

export const defaultPreferences: Preferences = {
  density: "comfortable", filter: "all", preview: true, reading: "split",
  newMail: true, reminders: false, sound: false, desktop: false,
  signatureEnabled: false, signature: "", displayName: "", initials: "", dateFormat: "short", timeFormat: "12", smartCompose: true,
};
export const accountPreferenceKey = (email: string) => "brandzyla.preferences." + email.toLowerCase();

function validatePreferences(input: unknown): Preferences | null {
  if (!isRecord(input)) return null;
  const filter = inboxFilters.find(({ value }) => value === input.filter)?.value;
  return {
    density: input.density === "compact" ? "compact" : "comfortable",
    filter: filter ?? "all",
    preview: typeof input.preview === "boolean" ? input.preview : defaultPreferences.preview,
    reading: input.reading === "list" ? "list" : "split",
    newMail: typeof input.newMail === "boolean" ? input.newMail : defaultPreferences.newMail,
    reminders: input.reminders === true,
    sound: input.sound === true,
    desktop: input.desktop === true,
    signatureEnabled: input.signatureEnabled === true,
    signature: typeof input.signature === "string" ? input.signature.slice(0, 2000) : "",
    displayName: typeof input.displayName === "string" ? input.displayName.trim().slice(0, 80) : "",
    initials: typeof input.initials === "string" ? input.initials.trim().slice(0, 3) : "",
    dateFormat: input.dateFormat === "numeric" ? "numeric" : "short",
    timeFormat: input.timeFormat === "24" ? "24" : "12",
    smartCompose: typeof input.smartCompose === "boolean" ? input.smartCompose : defaultPreferences.smartCompose,
  };
}

export function preferencesRecord(email: string) {
  return { key: accountPreferenceKey(email), defaults: defaultPreferences, validate: validatePreferences };
}

function validateTheme(input: unknown): Theme | null {
  return themes.find((theme) => theme === input) ?? null;
}

export const themeRecord = { key: "brandzyla.appearance", defaults: "system" as Theme, validate: validateTheme };
// Set the committed theme before the first paint. CSS resolves System and owns live OS changes.
export const themeBootstrap = `(() => {
  const key = ${JSON.stringify(themeRecord.key)};
  const themes = ${JSON.stringify(themes)};
  const sync = () => {
    let theme = "system";
    try {
      const saved = JSON.parse(localStorage.getItem(key));
      if (saved?.version === 1 && themes.includes(saved.data)) theme = saved.data;
    } catch {}
    document.documentElement.dataset.theme = theme;
  };
  sync();
  window.addEventListener("pageshow", sync);
  window.addEventListener("storage", (event) => {
    if (event.key === key || event.key === null) sync();
  });
  window.addEventListener(${JSON.stringify(localRecordChanged)}, (event) => {
    if (event.detail === key) sync();
  });
})();`;

export const defaultWidths = { sidebar: 250, list: 445 };
export type PanelWidths = typeof defaultWidths;
export const panelLimits = { sidebar: { min: 200, max: 360 }, list: { min: 320, max: 650 } };

function validateWidths(input: unknown): PanelWidths | null {
  if (!isRecord(input)) return null;
  const { sidebar, list } = input;
  if (typeof sidebar !== "number" || !Number.isFinite(sidebar) ||
      typeof list !== "number" || !Number.isFinite(list) ||
      sidebar < panelLimits.sidebar.min || sidebar > panelLimits.sidebar.max ||
      list < panelLimits.list.min || list > panelLimits.list.max) return null;
  return { sidebar: Math.round(sidebar), list: Math.round(list) };
}

export function layoutRecord(email: string) {
  return { key: "brandzyla.layout." + email.toLowerCase(), defaults: defaultWidths, validate: validateWidths };
}

export function profileInitials(email: string, profile: Pick<Preferences, "initials" | "displayName">) {
  return profile.initials || profile.displayName.split(/\s+/).map((word) => word[0]).slice(0, 2).join("").toUpperCase()
    || email.slice(0, 2).toUpperCase();
}

export function createMailDateFormatter(dateFormat: Preferences["dateFormat"], timeFormat: Preferences["timeFormat"]) {
  const date: Intl.DateTimeFormatOptions = dateFormat === "numeric"
    ? { month: "2-digit", day: "2-digit", year: "numeric" }
    : { month: "short", day: "numeric" };
  const dateOnly = new Intl.DateTimeFormat("en-US", date);
  const withTime = new Intl.DateTimeFormat("en-US", { ...date, hour: "numeric", minute: "2-digit", hour12: timeFormat === "12" });
  return (value: string, includeTime = false) => (includeTime ? withTime : dateOnly).format(new Date(value + "Z"));
}
