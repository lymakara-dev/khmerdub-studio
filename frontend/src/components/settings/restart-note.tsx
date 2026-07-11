/**
 * Shared "takes effect after restart" indicator (ADR-0019, "Frontend": "A
 * visible 'takes effect after restart' note wherever requires_restart is
 * true"). One small reusable component reads the actual `requiresRestart`
 * flag from `GET /settings` rather than every tab hard-coding its own
 * copy — every whitelisted key is backend-consumed and restart-gated
 * except `ui_theme` (ADR-0019's one live exception), so this renders
 * nothing when `requiresRestart` is false.
 */
interface RestartNoteProps {
  readonly requiresRestart: boolean;
}

export function RestartNote({ requiresRestart }: RestartNoteProps) {
  if (!requiresRestart) {
    return null;
  }
  return (
    <p className="text-xs text-muted-foreground" data-testid="restart-note">
      Takes effect after you restart KhmerDub Studio.
    </p>
  );
}
