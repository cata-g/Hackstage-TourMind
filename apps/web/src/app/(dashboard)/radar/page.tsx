import { RadarScreen } from "./RadarScreen";

export const metadata = { title: "Tour Radar · TourMind" };

export default function Page() {
  return (
    <>
      <div className="page-title">
        <h1>Tour Radar</h1>
      </div>
      <RadarScreen />
    </>
  );
}
