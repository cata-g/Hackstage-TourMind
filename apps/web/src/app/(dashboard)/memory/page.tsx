import { MemoryScreen } from "./MemoryScreen";

export const metadata = { title: "Tour Memory · TourMind" };

export default function Page() {
  return (
    <>
      <div className="page-title">
        <h1>Tour Memory</h1>
      </div>
      <MemoryScreen />
    </>
  );
}
