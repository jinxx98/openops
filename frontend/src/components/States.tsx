import { CircleAlert, LoaderCircle } from "lucide-react";
import type { ReactNode } from "react";

export function Loading({ label = "Loading" }: { label?: string }) {
  return (
    <output className="oo-state">
      <LoaderCircle aria-hidden="true" size={18} className="oo-spin" /> {label}…
    </output>
  );
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const message = error instanceof Error ? error.message : "Something went wrong.";
  return (
    <div className="oo-state" role="alert">
      <p>
        <CircleAlert aria-hidden="true" size={16} /> {message}
      </p>
      {onRetry && (
        <button type="button" className="oo-button" onClick={onRetry}>
          Try again
        </button>
      )}
    </div>
  );
}

export function EmptyState({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="oo-state">
      <p>
        <strong>{title}</strong>
      </p>
      {children}
    </div>
  );
}
