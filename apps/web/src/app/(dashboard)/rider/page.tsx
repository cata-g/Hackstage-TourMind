import { RiderScreen } from "./RiderScreen";

export const metadata = { title: "Rider · TourMind" };

export default function Page() {
  return (
    <>
      <div className="page-title">
        <h1>Rider Auditor</h1>
      </div>
      <RiderScreen />
    </>
  );
}
