import { Icon } from "@/components/ui/Icon";

export function SessionLoading() {
  return (
    <main className="session-loading" role="status">
      <span className="brand-mark"><Icon name="logo" size={23} /></span>
      <p>Checking demo session…</p>
    </main>
  );
}
