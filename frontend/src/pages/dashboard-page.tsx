import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import { RecentProjectsPanel } from "@/components/dashboard/recent-projects-panel";
import { SystemHealthPanel } from "@/components/dashboard/system-health-panel";
import { QueueStatusPanel } from "@/components/queue/queue-status-panel";
import { Button } from "@/components/ui/button";
import { useProjects } from "@/hooks/use-projects";
import { useQueueStatus } from "@/hooks/use-queue";
import { useSystemMetrics } from "@/hooks/use-system-metrics";

/**
 * Dashboard page (handbook parts 06/13/21; ADR-0020 WP-3). Three panels
 * per the page's own long-standing placeholder description: recent
 * projects, queue activity, and system health.
 *
 * Recent projects and queue activity reuse `useProjects`/`useQueueStatus`
 * — the same server-state queries the Projects and Queue pages already
 * use — so this page adds no duplicate data fetching, and the queue
 * panel reuses `QueueStatusPanel` itself for visual consistency with the
 * Queue page. System health is backed by the new `useSystemMetrics` poll
 * (`GET /api/v1/system/metrics`; ADR-0020 WP-1) — the first poll-based
 * query in this codebase, since that endpoint has no push event.
 */
export function DashboardPage() {
  const projectsQuery = useProjects();
  const queueStatusQuery = useQueueStatus();
  const metricsQuery = useSystemMetrics();

  return (
    <section className="flex flex-col gap-6">
      <header className="flex flex-col gap-2">
        <h1 className="text-2xl font-semibold tracking-tight">Dashboard</h1>
        <p className="text-sm text-muted-foreground">
          Overview of recent projects, queue activity, and system health.
        </p>
      </header>

      <DashboardSection title="Recent projects">
        {projectsQuery.isPending && (
          <LoadingPlaceholder label="Loading recent projects…" />
        )}
        {projectsQuery.isError && (
          <ErrorPlaceholder
            message={`The recent projects could not be loaded. ${projectsQuery.error.message}`}
            onRetry={() => void projectsQuery.refetch()}
          />
        )}
        {projectsQuery.isSuccess && (
          <RecentProjectsPanel projects={projectsQuery.data} />
        )}
      </DashboardSection>

      <DashboardSection
        title="Queue activity"
        action={
          <Link
            to="/queue"
            className="text-xs font-medium text-primary hover:underline"
          >
            View queue
          </Link>
        }
      >
        {queueStatusQuery.isPending && (
          <LoadingPlaceholder label="Loading queue activity…" />
        )}
        {queueStatusQuery.isError && (
          <ErrorPlaceholder
            message={`The queue status could not be loaded. ${queueStatusQuery.error.message}`}
            onRetry={() => void queueStatusQuery.refetch()}
          />
        )}
        {queueStatusQuery.isSuccess && (
          <QueueStatusPanel status={queueStatusQuery.data} />
        )}
      </DashboardSection>

      <DashboardSection title="System health">
        {metricsQuery.isPending && (
          <LoadingPlaceholder label="Loading system health…" />
        )}
        {metricsQuery.isError && (
          <ErrorPlaceholder
            message={`System health could not be loaded. ${metricsQuery.error.message}`}
            onRetry={() => void metricsQuery.refetch()}
          />
        )}
        {metricsQuery.isSuccess && (
          <SystemHealthPanel metrics={metricsQuery.data} />
        )}
      </DashboardSection>
    </section>
  );
}

interface DashboardSectionProps {
  readonly title: string;
  readonly action?: ReactNode;
  readonly children: ReactNode;
}

/** One dashboard panel's header + body, shared by all three sections. */
function DashboardSection({ title, action, children }: DashboardSectionProps) {
  return (
    <div role="region" aria-label={title} className="flex flex-col gap-3">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-sm font-semibold">{title}</h2>
        {action}
      </div>
      {children}
    </div>
  );
}

interface LoadingPlaceholderProps {
  readonly label: string;
}

function LoadingPlaceholder({ label }: LoadingPlaceholderProps) {
  return (
    <div className="flex flex-col gap-2" role="status">
      <p className="text-sm text-muted-foreground">{label}</p>
      <div className="h-16 animate-pulse rounded-lg border bg-accent/30" />
    </div>
  );
}

interface ErrorPlaceholderProps {
  readonly message: string;
  readonly onRetry: () => void;
}

function ErrorPlaceholder({ message, onRetry }: ErrorPlaceholderProps) {
  return (
    <div className="flex flex-col items-start gap-3 rounded-lg border border-destructive/50 p-4">
      <p className="text-sm text-destructive" role="alert">
        {message}
      </p>
      <Button variant="outline" size="sm" onClick={onRetry}>
        Retry
      </Button>
    </div>
  );
}
