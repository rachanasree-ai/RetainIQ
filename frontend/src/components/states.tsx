/* What a page shows while it has no data: loading, a problem, or nothing yet. */
import type { UseQueryResult } from "@tanstack/react-query";
import { CircleAlert } from "lucide-react";
import type { ReactNode } from "react";

import { describeError } from "../api/client";
import { Button } from "./ui";

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex gap-3 rounded-md bg-danger-soft p-4">
      <CircleAlert className="mt-0.5 size-5 shrink-0 text-danger" aria-hidden />
      <div>
        <p>{describeError(error)}</p>
        {onRetry && (
          <Button variant="secondary" className="mt-3" onClick={onRetry}>
            Try again
          </Button>
        )}
      </div>
    </div>
  );
}

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="px-4 py-10 text-center">
      <p className="font-semibold">{title}</p>
      {children && <div className="mx-auto mt-1 max-w-prose text-muted">{children}</div>}
    </div>
  );
}

export function Loading({ height = "h-40" }: { height?: string }) {
  return (
    <div role="status" className={`${height} animate-pulse rounded-md bg-line/60`}>
      <span className="sr-only">Loading…</span>
    </div>
  );
}

/** Handles loading and errors in one place, so a page only describes its data. */
export function Loaded<T>({
  query,
  height,
  children,
}: {
  query: UseQueryResult<T>;
  height?: string;
  children: (data: T) => ReactNode;
}) {
  if (query.data !== undefined) return children(query.data);
  if (query.error) {
    return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;
  }
  return <Loading height={height} />;
}
