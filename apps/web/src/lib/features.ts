// The feature routes of the dashboard, one folder each under src/app/(dashboard).
// Plain module (not "use client"), so server pages can use it too.
export const FEATURES = [
  { href: "/memory", label: "Tour Memory" },
  { href: "/report", label: "Show Report" },
  { href: "/rider", label: "Rider" },
  { href: "/crew", label: "Echipa" },
  { href: "/radar", label: "Tour Radar" },
  { href: "/planner", label: "Tour Planner" },
] as const;
