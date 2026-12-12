// Status colours shared by every feature: green / yellow / red, grey for "no data". Text always says it too.
export type Status = "green" | "yellow" | "red" | "grey";

const DEFAULT_LABEL: Record<Status, string> = { green: "verde", yellow: "galben", red: "roșu", grey: "fără date" };

export function StatusPill({ status, label }: { status: Status; label?: string }) {
  return <span className={`status-pill status-pill--${status}`}>{label ?? DEFAULT_LABEL[status]}</span>;
}
