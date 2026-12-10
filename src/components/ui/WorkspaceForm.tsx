import type { ReactNode } from "react";

export function WorkspaceCard({ title, description, children }: { title: string; description?: string; children: ReactNode }) {
  return <section className="workspace-card">
    <header><h2>{title}</h2>{description && <p>{description}</p>}</header>
    {children}
  </section>;
}

export function FormFeedback({ issue, success }: { issue?: string; success?: string }) {
  return <p className={issue ? "form-feedback form-error" : "form-feedback"}
    role={issue ? "alert" : "status"} hidden={!issue && !success}>{issue || success}</p>;
}
