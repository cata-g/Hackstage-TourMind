"use client";
// Placeholder used by the feature routes until their own issues fill them in.
import { useSession } from "./SessionProvider";
import { EmptyState, ErrorState } from "./States";

export function FeaturePage({ title, issue, description }: { title: string; issue: string; description: string }) {
  const { status, reload } = useSession();
  return (
    <>
      <div className="page-title">
        <h1>{title}</h1>
      </div>
      {status === "error" ? (
        <ErrorState message="Nu pot încărca datele turneului." onRetry={reload} />
      ) : (
        <EmptyState title="În lucru">
          {description} ({issue})
        </EmptyState>
      )}
    </>
  );
}
