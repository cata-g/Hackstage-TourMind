// Responses of the Show Report API (20 §8, #32). `data` is the report JSON (contracts/json/show_report.schema.json).
import type { ShowReport } from "@/contracts/json";
import type { TimelinePoint } from "./chart";

export type { ShowReport };
export type ReportSong = ShowReport["songs"][number];
export type ReportPeak = ShowReport["peaks"][number];

export interface StoredReport {
  id: string;
  created_at: string;
  model: string | null; // the model id, or "template"
  summary_text: string | null;
  data: ShowReport;
}

export interface ReportResponse {
  concert_id: string;
  status: "planned" | "today" | "done";
  data_label: "real" | "demonstrativ";
  can_generate: boolean;
  report: StoredReport | null;
  timeline: TimelinePoint[];
}

export interface MomentClip {
  media_id: string;
  source: "fan" | "pro" | "team";
  start_s: number;
  duration_s: number;
  sync_confidence: number | null;
  url: string | null;
}

export interface MomentClips {
  concert_id: string;
  t: number;
  data_label: "real" | "demonstrativ";
  clips: MomentClip[];
  message: string | null;
}

export interface ConcertOption {
  id: string;
  code: string;
  city: string;
  date: string;
  data_label: "real" | "demonstrativ";
  played: boolean;
}
