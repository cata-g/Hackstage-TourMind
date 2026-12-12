// `GET /api/me` (01 §10, #15): the user and their role on each tour; `demo_role` replaces it in demo mode.
export type Role = "tour_manager" | "artist" | "crew" | "label" | "photographer";

export interface TourMembership {
  tour_id: string;
  name: string;
  artist_name: string;
  role: Role;
  member_role: Role;
}

export interface Me {
  id: string;
  email: string;
  name: string;
  demo_mode: boolean;
  demo_role: Role | null;
  tours: TourMembership[];
}

export const ROLE_LABELS: Record<Role, string> = {
  tour_manager: "Tour manager",
  artist: "Artist",
  crew: "Echipă",
  label: "Label",
  photographer: "Fotograf",
};
