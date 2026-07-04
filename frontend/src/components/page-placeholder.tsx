interface PagePlaceholderProps {
  readonly title: string;
  readonly description: string;
}

/** Presentational placeholder shown while a page has no feature content yet. */
export function PagePlaceholder({ title, description }: PagePlaceholderProps) {
  return (
    <section className="flex flex-col gap-2">
      <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
      <p className="text-sm text-muted-foreground">{description}</p>
    </section>
  );
}
