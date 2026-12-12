// Answers of the Rider Auditor routes (21 §7, services/api/app/routers/rider.py; FastAPI `-> dict`, not typed yet).
export type CheckStatus = "green" | "yellow" | "red";

export interface RiderVersion {
  id: string;
  version: number;
  status: "pending" | "done" | "failed";
  error: string | null;
  created_at: string;
  title: string;
  requirements: number;
}

export interface RiderItem {
  id: string;
  category: string;
  item: string;
  item_normalized: string;
  qty: number;
  channel: string | null;
  spec: Record<string, number> | null;
  brought_by_band: boolean;
  notes: string | null;
  source_page: number | null;
  checked: boolean;
}

export interface Rider {
  id: string;
  version: number;
  status: RiderVersion["status"];
  error: string | null;
  message: string | null;
  extraction: { ok?: boolean; message?: string; source?: "llm" | "rules"; table_page?: number;
    channels?: { expected: number[]; missing: number[]; duplicated: number[]; unknown: number[] } } | null;
  document: { title: string; url: string | null };
  items: RiderItem[];
}

export interface AuditSummary {
  id: string;
  status: "pending" | "done" | "failed";
  counts: Counts | null;
  error: string | null;
  created_at: string;
  rider_version: number;
  venue: { name: string; city: string };
}

export interface Counts { green: number; yellow: number; red: number }

export interface Check {
  id: string;
  rider_item_id: string | null;
  label: string;
  status: CheckStatus;
  venue_value: string | null;
  reason: string;
  category: string | null;
  item_normalized: string | null;
  qty: number | null;
  source_page: number | null;
  brought_by_band: boolean | null;
}

export interface PlotElement {
  id: string;
  kind: "drums" | "keys" | "bass" | "guitar" | "vocal" | "monitor" | "power" | "riser" | "di" | "other";
  label: string;
  x_m: number;
  y_m: number;
  status: CheckStatus | null;
  check_ids: string[];
}

export interface StagePlot {
  stage: { width_m: number; depth_m: number };
  elements: PlotElement[];
}

export interface RiderEmail {
  id: string;
  to_email: string | null;
  subject: string;
  body: string;
  status: "draft" | "copied" | "opened_mailto";
}

export interface Audit {
  id: string;
  status: AuditSummary["status"];
  error: string | null;
  counts: Counts;
  stage_plot: StagePlot | null;
  created_at: string;
  rider: { id: string; version: number };
  concert: { id: string; code: string; date: string };
  venue: { id: string; name: string; city: string };
  can_edit: boolean;
  checks: Check[];
  email: RiderEmail | null;
}

export interface ConcertOption {
  id: string;
  code: string;
  city: string;
  date: string;
  venue?: string;
}
