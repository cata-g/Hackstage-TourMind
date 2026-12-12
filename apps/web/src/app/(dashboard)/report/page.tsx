import { ReportScreen } from "./ReportScreen";

export const metadata = { title: "Show Report · TourMind" };

export default function Page() {
  return (
    <>
      <div className="page-title">
        <h1>Show Report</h1>
      </div>
      <ReportScreen />
    </>
  );
}
