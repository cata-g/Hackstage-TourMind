// Empty and error states, so every page says what is going on instead of showing nothing.
import type { ReactNode } from "react";

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <section className="state state--empty" data-testid="empty-state">
      <h2>{title}</h2>
      {children && <div className="muted">{children}</div>}
    </section>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <section className="state state--error" role="alert" data-testid="error-state">
      <h2>Ceva n-a mers</h2>
      <p>{message}</p>
      {onRetry && (
        <button type="button" className="button" onClick={onRetry}>
          Încearcă din nou
        </button>
      )}
    </section>
  );
}
