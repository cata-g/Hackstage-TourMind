// Responses of GET /api/tours/{id}/radar and GET /api/concerts/{id}/radar (23 §13, #43–#45).
// Cost fields are absent for artist and label: the API strips them (TR-09), so they are optional here.
export type RadarStatus = "green" | "yellow" | "red" | "no_data" | "played";

export interface Pace {
  sold_to_date: number;
  capacity: number;
  days_before: number;
  sold_pct: number;
  expected_pct: number;
  ratio: number;
  status: "green" | "yellow" | "red";
  sold_out: boolean;
  label: string | null;
  projected: number;
  curve_label: string;
}

export interface Reaction {
  mean: number;
  moment: { song_ref: string; title: string; mean: number };
  n_songs: number;
}

export interface BreakEvenAlert {
  level: "red" | "yellow";
  text: string;
  disclaimer: string;
}

export interface ConcertItem {
  id: string;
  code: string;
  date: string;
  stage_time_local: string;
  city: string;
  venue_name: string;
  lat: number | null;
  lon: number | null;
  capacity: number;
  data_label: "real" | "demonstrativ";
  played: boolean;
  reaction: Reaction | null;
  radar_status: RadarStatus;
  radar_label: string | null;
  pace: Pace | null;
  ticket_price_ron?: number | null;
  cost_total_ron?: number | null;
  break_even?: number | null;
  break_even_alert?: BreakEvenAlert | null;
  cost_missing_message?: string | null;
}

export interface TourRadar {
  tour_id: string;
  today: string;
  curve_label: string;
  concerts: ConcertItem[];
}

export interface SalesDay {
  date: string;
  sold: number;
  cumulative: number;
  expected_cumulative: number | null;
}

export interface PlannedSong {
  position: number;
  ref: string;
  title: string;
  tempo: "slow" | "up";
  is_encore: boolean;
  score: number | null;
  n_concerts: number;
}

export interface SetlistChange {
  song: string;
  from: number;
  to: number;
  reason: string;
}

export interface SetlistPayload {
  target_concert_id: string;
  data_basis: string;
  previous_setlist: string[];
  setlist: string[];
  changes: SetlistChange[];
}

export interface PostPayload {
  target_concert_id: string;
  source_concert_id: string | null;
  teaser_render_id: string | null;
  caption: string;
  hashtags: string[];
  platforms: ("instagram_reels" | "tiktok")[];
  proposed_at: string;
  targeting_note: string;
  note?: string | null;
}

export type ApprovalStatus = "proposed" | "approved" | "edited" | "rejected";

interface ProposalBase {
  id: string;
  status: ApprovalStatus;
  comment: string | null;
  decided_at: string | null;
  created_at: string;
}

export interface PostProposal extends ProposalBase {
  kind: "post";
  payload: PostPayload;
  edited_payload: PostPayload | null;
  teaser: { id: string; status: string; url: string | null } | null;
}

export interface SetlistProposal extends ProposalBase {
  kind: "setlist";
  payload: SetlistPayload;
  edited_payload: SetlistPayload | null;
}

export type Proposal = PostProposal | SetlistProposal;

export interface ConcertRadar {
  today: string;
  concert: ConcertItem;
  sales_by_day: SalesDay[];
  sales_curve: { days_before: number; expected_share: number }[];
  curve_label: string;
  proposals: Proposal[];
  setlist: PlannedSong[];
}

export interface DecisionResult {
  approval: { id: string; status: ApprovalStatus; comment: string | null };
  warnings: string[];
  setlist: string[] | null;
  teaser: { id: string; status: string; download_url: string | null } | null;
}
