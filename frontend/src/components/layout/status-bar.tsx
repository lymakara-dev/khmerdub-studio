interface StatusBarProps {
  readonly message: string;
}

/** Status bar of the application shell. Displays the current status message. */
export function StatusBar({ message }: StatusBarProps) {
  return (
    <footer
      role="status"
      className="flex h-7 shrink-0 items-center border-t bg-background px-4"
    >
      <span className="text-xs text-muted-foreground">{message}</span>
    </footer>
  );
}
