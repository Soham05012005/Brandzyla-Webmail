export const workspacePages = {
  "/contacts": { label: "Contacts", description: "Manage the people you email regularly." },
  "/profile": { label: "My Profile", description: "Manage how you appear in your local demo workspace." },
  "/settings": { label: "Settings", description: "Choose how Brandzyla Mail looks and works in this browser." },
  "/help": { label: "Help & Support", description: "Find answers about your mailbox and demo account." },
} as const;

export type WorkspaceRoute = keyof typeof workspacePages;
export const accountRoutes = ["/profile", "/settings", "/help"] as const;
