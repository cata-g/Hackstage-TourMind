// Responses of GET /api/concerts/{id}/ingest and /media (10 §13, #25). Written by hand: the routes return plain dicts.
export interface IngestFigures {
  participants: number | null;
  files: number | null;
  clips: number | null;
  clips_placed: number | null;
  clips_synced: number | null;
  synced_pct: number | null;
  photos: number | null;
  photos_placed: number | null;
  errors_total: number;
  errors: Record<string, number>;
  by_status: Record<string, number>;
}

export interface SongCoverage {
  song_id: string;
  ref: string;
  title: string;
  position: number;
  start_t: number | null;
  end_t: number | null;
  duration_s: number | null;
  participants: number;
  covered_s: number;
}

export interface IngestPanel {
  concert_id: string;
  data_label: "real" | "demonstrativ";
  status: "planned" | "today" | "done";
  uploads_open: boolean;
  figures: IngestFigures;
  coverage: SongCoverage[];
}

export type MediaStatus = "uploaded" | "processing" | "placed" | "unplaced" | "failed" | "duplicate";
export type MediaSource = "fan" | "pro" | "team";

export interface MediaItem {
  id: string;
  type: "video" | "photo";
  source: MediaSource;
  status: MediaStatus;
  error: string | null;
  song_id: string | null;
  song_title: string | null;
  concert_offset_s: number | null;
  sync_confidence: number | null;
  duration_s: number | null;
  hidden: boolean;
  consent_promo: boolean;
  preview_url: string | null;
}

export interface MediaList {
  concert_id: string;
  count: number;
  media: MediaItem[];
}

/** The concerts of the chosen tour, from the Tour Radar list (same permissions: tour manager, artist, label). */
export interface ConcertOption {
  id: string;
  code: string;
  city: string;
  date: string;
  data_label: "real" | "demonstrativ";
  played: boolean;
}

export interface TourConcerts {
  concerts: ConcertOption[];
}

export const STATUS_LABELS: Record<MediaStatus, string> = {
  uploaded: "Încărcat",
  processing: "Se procesează",
  placed: "Plasat",
  unplaced: "Neplasat",
  failed: "Eșuat",
  duplicate: "Duplicat",
};

export const SOURCE_LABELS: Record<MediaSource, string> = { fan: "Fan", pro: "Fotograf", team: "Echipă" };

// 10 §11: what went wrong, in the tour manager's words
export const ERROR_LABELS: Record<string, string> = {
  unsupported_format: "format nesuportat",
  corrupt_file: "fișier deteriorat",
  no_audio: "fără sunet",
  sync_low_confidence: "piesă nerecunoscută",
  outside_concert: "în afara concertului",
  too_long: "peste 5 minute",
};
