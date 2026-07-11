import { useSystemInfo } from "@/hooks/use-system-info";

/**
 * General tab (part 21, Settings): read-only app/backend information.
 * Reuses the existing `useSystemInfo` hook (`GET /api/v1/system`) rather
 * than adding a new query — this tab has no setting fields of its own, so
 * there is nothing to save and no restart note.
 */
export function GeneralTab() {
  const systemInfoQuery = useSystemInfo();

  if (systemInfoQuery.isPending) {
    return (
      <p className="text-sm text-muted-foreground" role="status">
        Loading system information…
      </p>
    );
  }

  if (systemInfoQuery.isError) {
    return (
      <p className="text-sm text-destructive" role="alert">
        System information could not be loaded. {systemInfoQuery.error.message}
      </p>
    );
  }

  const info = systemInfoQuery.data;

  return (
    <dl className="grid grid-cols-[max-content_1fr] gap-x-6 gap-y-3 text-sm">
      <dt className="text-muted-foreground">Application</dt>
      <dd>{info.name}</dd>
      <dt className="text-muted-foreground">Version</dt>
      <dd>{info.version}</dd>
      <dt className="text-muted-foreground">Environment</dt>
      <dd>{info.environment}</dd>
      <dt className="text-muted-foreground">Backend Python version</dt>
      <dd>{info.pythonVersion}</dd>
      <dt className="text-muted-foreground">Platform</dt>
      <dd>{info.platform}</dd>
    </dl>
  );
}
