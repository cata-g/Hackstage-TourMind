// Honest labels (00 §6.6): demo or simulated data is marked as such wherever it is shown.
export function DemoDataBadge({ label = "date demonstrative" }: { label?: string }) {
  return (
    <span className="demo-badge" data-testid="demo-data-badge">
      {label}
    </span>
  );
}

/** Shows the badge only for rows whose `data_label` is "demonstrativ" (02 §2). */
export function DataLabel({ dataLabel }: { dataLabel?: string | null }) {
  return dataLabel === "demonstrativ" ? <DemoDataBadge /> : null;
}
